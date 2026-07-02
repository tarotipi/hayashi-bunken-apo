"""入力ソース処理：PDFテキスト抽出 / URL取得 / arXiv・CrossRefメタデータ取得"""

import re
import xml.etree.ElementTree as ET

import httpx

MAX_TEXT = 60000  # Geminiに渡す最大文字数（メタデータは冒頭にある）

_ARXIV_RE = re.compile(r"arxiv\.org/(?:abs|pdf)/(\d{4}\.\d{4,5}(?:v\d+)?)", re.I)
_DOI_RE = re.compile(r"\b(10\.\d{4,9}/[^\s\"'<>]+)", re.I)

_HTTP = dict(timeout=30.0, follow_redirects=True,
             headers={"User-Agent": "paper-manager/0.1"})


# ── PDF ───────────────────────────────────────────────────────────────
def extract_pdf_text(data: bytes) -> str:
    """PDFバイト列からテキスト抽出（CPUバウンド、to_threadで呼ぶこと）"""
    import fitz
    doc = fitz.open(stream=data, filetype="pdf")
    text = "\n".join(p.get_text() for p in doc)
    doc.close()
    return text[:MAX_TEXT]


# ── 著者名フォーマット ─────────────────────────────────────────────────
def _fmt_author(given: str, family: str, invert: bool) -> str:
    """Gemini抽出と同じ形式：1人目 "Last, F. M."、2人目以降 "F. M. Last" """
    initials = " ".join(f"{w[0]}." for w in (given or "").split() if w)
    if not initials:
        return family
    return f"{family}, {initials}" if invert else f"{initials} {family}"


# ── arXiv ─────────────────────────────────────────────────────────────
def detect_arxiv_id(url: str):
    m = _ARXIV_RE.search(url)
    return m.group(1) if m else None


async def fetch_arxiv_meta(arxiv_id: str):
    """arXiv APIからメタデータ取得（Gemini不要）。(meta, abstract) を返す"""
    api = f"https://export.arxiv.org/api/query?id_list={arxiv_id}"
    async with httpx.AsyncClient(**_HTTP) as client:
        res = await client.get(api)
        res.raise_for_status()
    ns = {"a": "http://www.w3.org/2005/Atom"}
    entry = ET.fromstring(res.text).find("a:entry", ns)
    if entry is None or entry.find("a:title", ns) is None:
        raise ValueError(f"arXiv ID {arxiv_id} が見つかりません")

    names = [n.text.strip() for n in entry.findall("a:author/a:name", ns) if n.text]
    authors = []
    for i, name in enumerate(names):
        parts = name.rsplit(" ", 1)
        given, family = (parts[0], parts[1]) if len(parts) == 2 else ("", name)
        authors.append(_fmt_author(given, family, invert=(i == 0)))

    title = re.sub(r"\s+", " ", entry.find("a:title", ns).text or "").strip()
    abstract = re.sub(r"\s+", " ", entry.findtext("a:summary", "", ns)).strip()
    published = entry.findtext("a:published", "", ns)

    meta = {
        "title": title,
        "authors": authors,
        "year": published[:4] or None,
        "journal": "arXiv",
        "volume": None, "issue": None, "pages": None,
        "doi": f"10.48550/arXiv.{arxiv_id.split('v')[0]}",
        "keywords": [],
        "source_type": "journal",
        "publisher": None,
        "url": f"https://arxiv.org/abs/{arxiv_id}",
        "summary_ja": None,
    }
    return meta, abstract


# ── CrossRef (DOI) ────────────────────────────────────────────────────
def detect_doi(url: str):
    m = _DOI_RE.search(url)
    return m.group(1).rstrip(".,;)") if m else None


_CROSSREF_TYPES = {
    "journal-article": "journal",
    "book": "book",
    "monograph": "book",
    "book-chapter": "chapter",
    "proceedings-article": "conference",
}


async def fetch_crossref_meta(doi: str):
    """CrossRef APIからメタデータ取得（無料・キー不要）。(meta, abstract) を返す"""
    async with httpx.AsyncClient(**_HTTP) as client:
        res = await client.get(f"https://api.crossref.org/works/{doi}")
        res.raise_for_status()
    m = res.json()["message"]

    authors = []
    for i, a in enumerate(m.get("author") or []):
        family = a.get("family") or a.get("name") or ""
        authors.append(_fmt_author(a.get("given", ""), family, invert=(i == 0)))

    year = None
    for k in ("published-print", "published-online", "issued"):
        parts = (m.get(k) or {}).get("date-parts") or [[]]
        if parts[0] and parts[0][0]:
            year = str(parts[0][0])
            break

    # abstractはJATS XMLで来るのでタグを除去
    abstract = re.sub(r"<[^>]+>", " ", m.get("abstract") or "")
    abstract = re.sub(r"\s+", " ", abstract).strip()

    meta = {
        "title": (m.get("title") or [""])[0],
        "authors": authors,
        "year": year,
        "journal": (m.get("container-title") or [None])[0],
        "volume": m.get("volume"),
        "issue": m.get("issue"),
        "pages": m.get("page"),
        "doi": m.get("DOI") or doi,
        "keywords": m.get("subject") or [],
        "source_type": _CROSSREF_TYPES.get(m.get("type"), "journal"),
        "publisher": m.get("publisher"),
        "url": m.get("URL") or f"https://doi.org/{doi}",
        "summary_ja": None,
    }
    return meta, abstract


# ── 一般URL ───────────────────────────────────────────────────────────
async def fetch_url_text(url: str) -> str:
    """一般URLからテキスト抽出。PDFならfitz、HTMLならBeautifulSoup"""
    async with httpx.AsyncClient(**_HTTP) as client:
        res = await client.get(url)
        res.raise_for_status()

    ctype = res.headers.get("content-type", "")
    if "pdf" in ctype or url.lower().endswith(".pdf"):
        return extract_pdf_text(res.content)

    from bs4 import BeautifulSoup
    soup = BeautifulSoup(res.text, "html.parser")
    for tag in soup(["script", "style", "nav", "footer", "header"]):
        tag.decompose()
    text = re.sub(r"\n{3,}", "\n\n", soup.get_text("\n")).strip()
    return text[:MAX_TEXT]


async def resolve_url(url: str):
    """URLを解決して (meta or None, text) を返す。

    arXiv / DOI はAPIで直接メタデータ取得（Gemini不要パス）。
    それ以外は本文テキストのみ返し、メタデータ抽出はGeminiに任せる。
    """
    arxiv_id = detect_arxiv_id(url)
    if arxiv_id:
        return await fetch_arxiv_meta(arxiv_id)
    doi = detect_doi(url)
    if doi:
        return await fetch_crossref_meta(doi)
    return None, await fetch_url_text(url)
