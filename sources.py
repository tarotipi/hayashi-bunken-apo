"""入力ソース処理：PDFテキスト抽出・サムネイル / URL取得 / arXiv・CrossRefメタデータ取得"""

import asyncio
import ipaddress
import re
import socket
import xml.etree.ElementTree as ET
from urllib.parse import urljoin, urlparse

import httpx

MAX_TEXT = 60000  # Geminiに渡す最大文字数（メタデータは冒頭にある）

_ARXIV_RE = re.compile(r"arxiv\.org/(?:abs|pdf)/(\d{4}\.\d{4,5}(?:v\d+)?)", re.I)
_DOI_RE = re.compile(r"\b(10\.\d{4,9}/[^\s\"'<>]+)", re.I)

# 多くの学術サイト（files.eric.ed.gov・doaj・政府/大学等）はbotのUAを弾くため
# ブラウザ相当のヘッダーで取得する
_HTTP = dict(timeout=30.0, follow_redirects=True, headers={
    "User-Agent": ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                   "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"),
    "Accept": "text/html,application/xhtml+xml,application/xml,application/pdf;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9,ja;q=0.8",
})


class BlockedError(Exception):
    """サイトがbotアクセスをブロックしている（403等）"""


class UnsafeURLError(Exception):
    """SSRF対策: ループバック/プライベート/リンクローカルなど内部ネットワークを
    指すURLへのアクセスを拒否した"""


def _is_public_host(hostname: str) -> bool:
    """ホスト名が解決するIPが、すべて公開インターネット上のアドレスかを確認する。
    デプロイ後にクラウドの内部メタデータ(169.254.169.254等)や社内ネットワークへの
    プローブに悪用されないようにするための最小限のガード。"""
    try:
        infos = socket.getaddrinfo(hostname, None)
    except socket.gaierror:
        return False
    if not infos:
        return False
    for info in infos:
        try:
            ip = ipaddress.ip_address(info[4][0])
        except ValueError:
            return False
        if (ip.is_private or ip.is_loopback or ip.is_link_local or
                ip.is_reserved or ip.is_multicast or ip.is_unspecified):
            return False
    return True


def _assert_safe_url(url: str) -> None:
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https"):
        raise UnsafeURLError(f"{parsed.scheme}: 形式のURLは扱えません（http/httpsのみ対応）")
    if not parsed.hostname:
        raise UnsafeURLError("URLの形式が正しくありません")
    if not _is_public_host(parsed.hostname):
        raise UnsafeURLError(
            "このURLは内部/プライベートネットワークを指しているため取得できません。")


# ── PDF ───────────────────────────────────────────────────────────────
def extract_pdf_text(data: bytes) -> str:
    """PDFバイト列からテキスト抽出（CPUバウンド、to_threadで呼ぶこと）"""
    import fitz
    doc = fitz.open(stream=data, filetype="pdf")
    text = "\n".join(p.get_text() for p in doc)
    doc.close()
    return text[:MAX_TEXT]


# スキャン資料・デザインされたファクトシートは中身が画像で、テキスト層がタイトル程度しか
# 無いことがある（実例: RANASのファクトシート = 2ページで86文字）。そのままGeminiに渡すと
# 著者も発行組織も取れず、巻末が「2023, "タイトル"」と年から始まってしまうため、
# テキストが乏しいPDFは本文テキストではなくPDF本体をGeminiに読ませる（vision）。
PDF_TEXT_MIN = 300


def is_text_poor(text: str) -> bool:
    """テキスト抽出がほぼ失敗している（＝画像主体のPDF）か"""
    return len((text or "").strip()) < PDF_TEXT_MIN


def is_homepage_url(u: str) -> bool:
    """組織のトップページ（例: https://www.ranas.ch/）か。

    PDFを直接アップロードしたとき、Geminiがフッターのロゴから組織のトップページを
    urlとして返してくることがある。これを採用すると巻末がパターン②になり
    「（https://www.ranas.ch/：2026年7月12日取得）」という無意味なURLが付いてしまうので、
    文書そのものを指していないURLは捨てる。"""
    try:
        p = urlparse((u or "").strip())
    except ValueError:
        return False
    return bool(p.netloc) and p.path.strip("/") == "" and not p.query


def make_thumbnail(data: bytes, out_path, width: int = 320):
    """PDF1ページ目をサムネイルPNGに（CPUバウンド、to_threadで呼ぶこと）"""
    import fitz
    doc = fitz.open(stream=data, filetype="pdf")
    page = doc[0]
    zoom = width / page.rect.width
    pix = page.get_pixmap(matrix=fitz.Matrix(zoom, zoom))
    pix.save(str(out_path))
    doc.close()


# ── 著者名フォーマット ─────────────────────────────────────────────────
def _fmt_author(given: str, family: str, invert: bool) -> str:
    """Gemini抽出と同じ形式：1人目 "Last, F. M."、2人目以降 "F. M. Last"
    複合名は "Hans-Joachim" → "H.-J." のようにハイフンを保つ"""
    initials = " ".join(
        "-".join(f"{p[0]}." for p in w.split("-") if p)
        for w in (given or "").split() if w)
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
    "posted-content": "journal",     # プレプリント
    "book": "book",
    "monograph": "book",
    "book-chapter": "chapter",
    "proceedings-article": "chapter",
    "report": "report",
    "report-component": "report",
    "dissertation": "thesis",
}

# ScienceDirect（Elsevier）の記事URLに入っている PII（例: /pii/S2405844025024776）。
# このサイトはbotを403で弾くが、CrossRefが PII を alternative-id として持っているので
# PII → DOI → CrossRef と辿れば、ページを1度も開かずに正確なメタデータが取れる。
_PII_RE = re.compile(r"/pii/(S\d{4}[0-9X]{9,})", re.I)


def detect_pii(url: str):
    m = _PII_RE.search(url or "")
    return m.group(1).upper() if m else None


def _norm_title(s: str) -> str:
    return re.sub(r"[^a-z0-9]", "", (s or "").lower())


async def crossref_by_title(title: str):
    """タイトルからCrossRefの正式な書誌情報を引く（見つからなければ None）。

    bot拒否サイト（ResearchGate等）ではGeminiの検索でタイトルしか分からないことがある。
    そのタイトルでCrossRefを引き直せば、著者・誌名・巻号ページを推測なしで確定できる
    （実際、ResearchGateのURLスラッグをそのまま使って著者が "Mirzaei_Alavijeh" と
      アンダースコア入りになる事故が起きた）。別論文を掴まないようタイトル一致を検証する。
    """
    title = (title or "").strip()
    if len(title) < 12:
        return None
    try:
        async with httpx.AsyncClient(**_HTTP) as client:
            res = await client.get("https://api.crossref.org/works",
                                   params={"query.bibliographic": title, "rows": 3})
            res.raise_for_status()
        items = res.json()["message"]["items"]
    except Exception as e:
        print(f"⚠ CrossRefのタイトル検索に失敗: {e}")
        return None
    want = _norm_title(title)
    for it in items:
        got = _norm_title((it.get("title") or [""])[0])
        if got and (got == want or got.startswith(want[:60]) or want.startswith(got[:60])):
            return it.get("DOI")
    return None


async def pii_to_doi(pii: str):
    """PII（Elsevier）→ DOI。CrossRefの alternative-id 検索。見つからなければ None"""
    try:
        async with httpx.AsyncClient(**_HTTP) as client:
            res = await client.get("https://api.crossref.org/works",
                                   params={"filter": f"alternative-id:{pii}", "rows": 1})
            res.raise_for_status()
        items = res.json()["message"]["items"]
        return items[0].get("DOI") if items else None
    except Exception as e:
        print(f"⚠ PII→DOI 解決に失敗 ({pii}): {e}")
        return None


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
        "place": m.get("publisher-location"),
        "url": m.get("URL") or f"https://doi.org/{doi}",
        "summary_ja": None,
    }
    return meta, abstract


# ── 学術サイトの citation_* メタタグ（Highwire Press タグ） ──────────────
# PubMed・ScienceDirect・Springer・Wiley・J-STAGE等は、正しい書誌情報を
# <meta name="citation_author"> 等で機械可読に公開している。これを読めば
# Geminiに推測させる必要が無い（実際、これを使わなかったせいでPubMedの著者が
# サイト名の "PubMed" になってしまっていた）。
_CITATION_TAGS = {
    "citation_title": "title",
    "citation_journal_title": "journal",
    "citation_conference_title": "journal",
    "citation_volume": "volume",
    "citation_issue": "issue",
    "citation_doi": "doi",
    "citation_publisher": "publisher",
    "citation_dissertation_institution": "publisher",
    "citation_technical_report_institution": "publisher",
}
_YEAR_IN_DATE_RE = re.compile(r"(\d{4})")


def _parse_citation_author(raw: str):
    """citation_author の値 → (given, family)
    "Mosler HJ" / "Mosler, Hans-Joachim" / "Hans-Joachim Mosler" のどれでも扱う"""
    raw = (raw or "").strip().rstrip(";,")
    if not raw:
        return None
    if "," in raw:
        family, given = [s.strip() for s in raw.split(",", 1)]
        return given, family
    words = raw.split()
    if len(words) == 1:
        return "", words[0]
    last = words[-1]
    # "Mosler HJ" 形式（末尾がイニシャルの塊）
    if last.isupper() and len(last) <= 3 and last.isalpha():
        return " ".join(last), " ".join(words[:-1])
    return " ".join(words[:-1]), last


def extract_citation_meta(soup) -> dict:
    """citation_* メタタグから書誌情報を組み立てる。取れなければ空dict"""
    def vals(name):
        return [t.get("content", "").strip()
                for t in soup.find_all("meta", attrs={"name": name})
                if t.get("content", "").strip()]

    meta = {}
    for tag, key in _CITATION_TAGS.items():
        v = vals(tag)
        if v and not meta.get(key):
            meta[key] = v[0]

    # 著者: citation_author が複数 or citation_authors がセミコロン区切り
    raw_authors = vals("citation_author")
    if not raw_authors:
        for joined in vals("citation_authors"):
            raw_authors += [a for a in joined.split(";") if a.strip()]
    authors = []
    for i, raw in enumerate(raw_authors):
        parsed = _parse_citation_author(raw)
        if parsed:
            authors.append(_fmt_author(parsed[0], parsed[1], invert=(i == 0)))
    if authors:
        meta["authors"] = authors

    for tag in ("citation_publication_date", "citation_date", "citation_year",
                "citation_online_date"):
        for v in vals(tag):
            m = _YEAR_IN_DATE_RE.search(v)
            if m:
                meta["year"] = m.group(1)
                break
        if meta.get("year"):
            break

    first = (vals("citation_firstpage") or [""])[0]
    last = (vals("citation_lastpage") or [""])[0]
    if first:
        meta["pages"] = f"{first}-{last}" if last and last != first else first

    if meta.get("journal"):
        meta["source_type"] = "journal"
    elif vals("citation_dissertation_institution"):
        meta["source_type"] = "thesis"
    elif vals("citation_technical_report_institution"):
        meta["source_type"] = "report"

    # タイトルと著者の両方が取れて初めて「使えるメタデータ」とみなす
    return meta if (meta.get("title") and meta.get("authors")) else {}


# ── 一般URL ───────────────────────────────────────────────────────────
async def fetch_arxiv_pdf(arxiv_id: str):
    """arXivからPDF本体を取得（失敗してもNoneを返してアブストラクトで続行）"""
    try:
        async with httpx.AsyncClient(**_HTTP) as client:
            res = await client.get(f"https://arxiv.org/pdf/{arxiv_id}")
            res.raise_for_status()
        return res.content if res.content[:4] == b"%PDF" else None
    except Exception:
        return None


async def fetch_url_general(url: str):
    """一般URLから (text, pdf_bytes or None, citation_meta) を返す。
    citation_meta は学術サイトの citation_* メタタグから取れた書誌情報（無ければ空dict）。

    SSRF対策: リダイレクトを自動追従(follow_redirects)させると、外部の攻撃者が
    用意したURLがサーバー内部/プライベートネットワークへリダイレクトすることで
    最初のURLチェックを迂回できてしまう。そのため追従を無効化し、リダイレクト
    先を1ホップごとに検証しながら手動でたどる。"""
    _assert_safe_url(url)
    async with httpx.AsyncClient(**{**_HTTP, "follow_redirects": False}) as client:
        for _ in range(6):  # 通常のリダイレクト連鎖は数回以内に収まる
            res = await client.get(url)
            if res.status_code not in (301, 302, 303, 307, 308):
                break
            location = res.headers.get("location")
            if not location:
                break
            url = urljoin(url, location)
            _assert_safe_url(url)
        else:
            raise UnsafeURLError("リダイレクトが多すぎます")
    if res.status_code in (401, 403, 429):
        raise BlockedError(
            "このサイトはbot（自動アクセス）をブロックしているため取得できませんでした。"
            "お手数ですが、PDFをダウンロードして直接アップロードしてください。")
    res.raise_for_status()

    ctype = res.headers.get("content-type", "")
    if "pdf" in ctype or url.lower().endswith(".pdf") or res.content[:4] == b"%PDF":
        text = await asyncio.to_thread(extract_pdf_text, res.content)
        return text, res.content, {}

    from bs4 import BeautifulSoup
    soup = BeautifulSoup(res.text, "html.parser")

    # 学術サイトが機械可読に公開している書誌情報（あればGeminiの推測より正確）
    cite_meta = extract_citation_meta(soup)

    # ページの「主体」を示す手がかりは、本文除去より先に取っておく（headerタグ内にある場合があるため）
    signals = _extract_page_signals(soup)
    _strip_noise(soup)

    text = re.sub(r"\n{3,}", "\n\n", soup.get_text("\n")).strip()
    if signals:
        text = signals + "\n\n【本文】\n" + text
    return text[:MAX_TEXT], None, cite_meta


# ── ページの主体情報の抽出（組織著者の誤判定対策） ───────────────────────
_NOISE_PATTERN = re.compile(
    r"sidebar|related|partner|sponsor|footer|banner|widget|share|social|"
    r"cookie|subscribe|newsletter|comment|advert|promo",
    re.I,
)


# <title>タグでページタイトルとサイト名をつなぐ定番の区切り文字
# （" - " はタイトル自体に含まれることも多いため他より優先度を下げて最後に試す）
_TITLE_SEPS = [" | ", " :: ", " » ", " — ", " – ", " - "]


def _split_title_sitename(raw_title: str, site_name_hint: str = ""):
    """<title>タグの「記事タイトル | サイト名」形式からサイト名部分を切り離す。
    戻り値: (記事タイトルらしき部分, サイト名らしき部分 or "")
    og:site_nameが取れていればそれを手がかりに正しい側を判定し、
    無ければ「短い方をサイト名とみなす」ヒューリスティックで代用する。"""
    raw_title = (raw_title or "").strip()
    if not raw_title:
        return "", ""

    for sep in _TITLE_SEPS:
        if sep not in raw_title:
            continue
        left, _, right = raw_title.rpartition(sep)
        if not left or not right:
            continue
        left, right = left.strip(), right.strip()
        if site_name_hint:
            hint = site_name_hint.strip().lower()
            if hint and hint in right.lower():
                return left, right
            if hint and hint in left.lower():
                return right, left
        # ヒントが無い/一致しない場合: 「記事タイトル | サイト名」（サイト名が末尾）が
        # 圧倒的に多い慣習なのでそれを既定にする。ただし右側が長い説明文で左側が
        # 短ければ「サイト名 - 記事タイトル」の逆順とみなす
        if len(right) > 45 and len(left) <= 45:
            return right, left
        return left, right

    return raw_title, ""


def _extract_page_signals(soup) -> str:
    """<title>・見出し・パンくず・ロゴaltなど「このページの主体」を示す手がかりを、
    ノイズ除去前のsoupから抜き出す。組織著者判定でリンク集・提携先ロゴ群を
    本体と誤認しないよう、Geminiへの入力冒頭に明示する。
    <title>は「記事タイトル | サイト名」形式が多いためサイト名を切り離し、
    記事の見出し（h1等）が別途取れる場合はそちらを優先表示する。"""
    lines = []

    site_meta = soup.select_one('meta[property="og:site_name"]')
    site_name_hint = site_meta.get("content", "").strip() if site_meta else ""

    h1 = soup.find("h1")
    h1_text = h1.get_text(strip=True) if h1 else ""

    raw_title = soup.title.get_text(strip=True) if soup.title else ""
    title_clean, site_name_guess = _split_title_sitename(raw_title, site_name_hint)
    site_name = site_name_hint or site_name_guess

    # 見出し(h1)が取れているならそちらを本文タイトルとして優先表示。
    # <title>由来のタイトルは「サイト名を除いた版」を参考情報として併記する
    if h1_text:
        lines.append(f"見出し（記事タイトルはこちらを優先）: {h1_text}")
        if title_clean and title_clean != h1_text:
            lines.append(f"タイトルタグ（参考・サイト名除去済み）: {title_clean}")
    elif title_clean:
        lines.append(f"タイトル（サイト名を除去済み）: {title_clean}")

    if site_name:
        lines.append(f"サイト名/運営組織（推定）: {site_name}")

    crumb = soup.select_one(
        '[aria-label*="breadcrumb" i], .breadcrumb, .breadcrumbs, '
        '[class*="breadcrumb" i], [itemtype*="BreadcrumbList" i]')
    if crumb:
        parts = [a.get_text(strip=True) for a in crumb.find_all("a") if a.get_text(strip=True)]
        if parts:
            lines.append(f"パンくず: {' > '.join(parts)}")

    logo = soup.select_one(
        'header img[alt], img[class*="logo" i][alt], img[id*="logo" i][alt]')
    if logo and logo.get("alt", "").strip():
        lines.append(f"ロゴ: {logo['alt'].strip()}")

    if not lines:
        return ""
    return "【ページの主体情報（このページの発行元・著者の手がかり。下部のリンク集や" \
           "提携先ロゴは主体ではないので著者候補にしないこと）】\n" + "\n".join(lines)


def _strip_noise(soup) -> None:
    """本文と無関係なノイズ（ナビ・フッター・サイドバー・リンク集）を除去"""
    for tag in soup(["script", "style", "nav", "footer", "header", "aside"]):
        tag.decompose()
    for tag in soup.find_all(class_=_NOISE_PATTERN):
        tag.decompose()
    for tag in soup.find_all(id=_NOISE_PATTERN):
        tag.decompose()
    # リンクだけがずらっと並ぶ「リンク集」ブロック（関連機関・提携先など）を除去。
    # 本文の段落中リンクは巻き込まない、大量リンクのブロック限定
    for tag in list(soup.find_all(["ul", "ol", "div"])):
        if tag.decomposed:
            continue  # 親が既に除去済みで自分もツリーから外れている
        links = tag.find_all("a")
        if len(links) < 5:
            continue
        link_text_len = sum(len(a.get_text(strip=True)) for a in links)
        total_text_len = len(tag.get_text(strip=True))
        if total_text_len and link_text_len / total_text_len > 0.8:
            tag.decompose()


async def resolve_url(url: str):
    """URLを解決して (meta or None, text, pdf_bytes or None) を返す。

    メタデータは「推測しない経路」を優先する（この順で確度が高い）:
    1. arXiv: APIでメタデータ + PDF本体も自動取得（全文解析・サムネ用）
    2. URL内のDOI: CrossRef APIで正確な書誌情報
    3. ScienceDirect等のPII: CrossRefでPII→DOIに変換してから同上
       （このサイトはbotを403で弾くが、ページを開かずに済むので影響を受けない）
    4. ページの citation_* メタタグ（PubMed等が公開している正しい書誌情報）
       DOIが載っていればCrossRefで裏を取る
    5. どれも無ければテキストだけ返し、メタデータ抽出はGeminiに任せる
    """
    arxiv_id = detect_arxiv_id(url)
    if arxiv_id:
        meta, abstract = await fetch_arxiv_meta(arxiv_id)
        pdf = await fetch_arxiv_pdf(arxiv_id)
        text = (await asyncio.to_thread(extract_pdf_text, pdf)) if pdf else abstract
        return meta, text, pdf

    doi = detect_doi(url)
    if not doi:
        pii = detect_pii(url)
        if pii:
            doi = await pii_to_doi(pii)
    if doi:
        meta, abstract = await fetch_crossref_meta(doi)
        return meta, abstract, None

    text, pdf, cite_meta = await fetch_url_general(url)
    if cite_meta:
        # DOIが書いてあればCrossRefの方が正確（種別・ページ・出版社まで揃う）
        if cite_meta.get("doi"):
            try:
                meta, abstract = await fetch_crossref_meta(cite_meta["doi"])
                return meta, text or abstract, pdf
            except Exception as e:
                print(f"⚠ citation_doi からのCrossRef取得に失敗: {e}")
        cite_meta.setdefault("url", url)
        return cite_meta, text, pdf
    return None, text, pdf
