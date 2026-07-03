"""引用フォーマット（CSL準拠実装・フェーズ3）

custom-style-en.csl / custom-style-ja.csl の出力仕様をコードで再現する。
汎用CSLプロセッサは使わず、この2スタイルの挙動を直接実装（依存削減・挙動が読める）。
仕様の根拠は各CSLファイル内のコメント・属性値。テストは scripts/test_citations.py。

イタリックは既存慣行どおり *Journal* のアスタリスク表記。

CSLからの意図的な逸脱（1点）:
  en/jaともCSLの access マクロは「URL変数があれば常に」出力するが、
  arXiv/CrossRef登録では雑誌論文にもURLが入るため、URL付記は source_type が
  webpage の場合に限定する（雑誌論文の参考文献にURLがぶら下がるのを防ぐ）。
"""

import datetime
import re

_JA_RE = re.compile(r"[぀-ヿ㐀-䶿一-鿿]")  # かな・CJK


# ── 言語判定 ──────────────────────────────────────────────────────────
def detect_lang(meta=None, analysis=None) -> str:
    """Gemini判定（analysis.language）優先、なければ日本語文字の有無で判定"""
    if analysis and analysis.get("language") in ("ja", "en"):
        return analysis["language"]
    m = meta or {}
    sample = (m.get("title") or "") + "".join(m.get("authors") or [])
    return "ja" if _JA_RE.search(sample) else "en"


# ── 共通ヘルパー ──────────────────────────────────────────────────────
def _year(m, lang):
    y = m.get("year")
    if y:
        return str(y)
    return "年不詳" if lang == "ja" else "n.d."


def _surname_en(author: str) -> str:
    """"Last, F. M." → Last / "F. M. Last" → Last"""
    author = (author or "").strip()
    if "," in author:
        return author.split(",")[0].strip()
    parts = author.split()
    return parts[-1] if parts else author


def _surname_ja(author: str) -> str:
    """"山田 太郎" → 山田（姓 名の先頭）。スペース無しならそのまま"""
    author = (author or "").strip()
    if "," in author:  # 欧文形式で入ってしまった場合
        return author.split(",")[0].strip()
    parts = author.split()
    return parts[0] if parts else author


def _fmt_accessed_en(d: datetime.date) -> str:
    return f"{d.strftime('%B')} {d.day}, {d.year}"  # July 4, 2026（日はゼロ埋めなし）


def _fmt_accessed_ja(d: datetime.date) -> str:
    return f"{d.year}年{d.month}月{d.day}日"


# ── 本文中引用 ────────────────────────────────────────────────────────
def fmt_intext(m, lang="en"):
    authors = m.get("authors") or []
    yr = _year(m, lang)

    if lang == "ja":
        # citation: et-al-min=3 use-first=1, 区切り「・」, et-al「 他」, 著者と年は半角スペース
        if not authors:
            return f"（不明 {yr}）"
        names = [_surname_ja(a) for a in authors]
        if len(names) == 1:
            return f"（{names[0]} {yr}）"
        if len(names) == 2:
            return f"（{names[0]}・{names[1]} {yr}）"
        return f"（{names[0]} 他 {yr}）"

    # en citation: et-al-min=3 use-first=1, and="text"
    if not authors:
        return f"(Unknown, {yr})"
    names = [_surname_en(a) for a in authors]
    if len(names) == 1:
        return f"({names[0]}, {yr})"
    if len(names) == 2:
        return f"({names[0]} and {names[1]}, {yr})"
    return f"({names[0]} et al., {yr})"


# ── 文献リスト（英語） ─────────────────────────────────────────────────
def _initialize_en(author: str, invert: bool) -> str:
    """CSLの initialize-with=". " 相当：名をイニシャル化（入力の形式に関わらず）。
    "Noam Shazeer" → "N. Shazeer" / "Vaswani, Ashish" → "Vaswani, A." / 既にイニシャルなら不変
    """
    author = (author or "").strip()
    if "," in author:
        family, given = [s.strip() for s in author.split(",", 1)]
    else:
        parts = author.split()
        if len(parts) < 2:
            return author  # 単一語（組織名など）はそのまま
        family, given = parts[-1], " ".join(parts[:-1])
    initials = " ".join(f"{w[0]}." for w in given.split() if w and w[0].isalpha())
    if not initials:
        return family
    return f"{family}, {initials}" if invert else f"{initials} {family}"


def _authors_en_bib(authors):
    """bibliography: et-al-min=4 use-first=3, and="text", delimiter-precedes-last=always
    1人目 "Last, F. M."（倒置）、2人目以降 "F. M. Last" """
    if not authors:
        return "Unknown"
    a = [_initialize_en(x, invert=(i == 0)) for i, x in enumerate(authors)]
    if len(a) == 1:
        return a[0]
    if len(a) == 2:
        return f"{a[0]}, and {a[1]}"
    if len(a) == 3:
        return f"{a[0]}, {a[1]}, and {a[2]}"
    return f"{a[0]}, {a[1]}, {a[2]}, et al."


def _reference_en(m, accessed):
    st  = m.get("source_type") or "journal"
    ti  = m.get("title") or ""
    j   = m.get("journal") or ""
    pub = m.get("publisher") or ""
    url = m.get("url") or ""

    # layout: author, year, "title," container, volume, issue, pp. → 最後に "."
    parts = [_authors_en_bib(m.get("authors") or []), _year(m, "en")]
    rest = []
    if st == "book":
        rest = [pub]
    elif st in ("chapter", "conference"):
        # container-titleは斜体、publisherは平体（CSL containerマクロ）
        rest = ([f"*{j}*"] if j else []) + ([pub] if pub else [])
    elif st == "webpage":
        rest = [x for x in (j, pub) if x]
    else:  # journal / magazine
        rest = [f"*{j}*" if j else "",
                str(m.get("volume") or ""), str(m.get("issue") or "")]
        rest = [r for r in rest if r]
    if m.get("pages"):
        rest.append(f"pp.{m['pages']}")

    # punctuation-in-quote: タイトル直後に要素が続くならカンマを引用符の内側へ
    title_part = f'"{ti},"' if rest else f'"{ti}"'
    ref = ", ".join(parts + [title_part]).rstrip(",") if not rest \
        else ", ".join(parts) + f", {title_part} " + ", ".join(rest)
    # ↑ タイトルが最後: `A, 2023, "Title"` / 続きあり: `A, 2023, "Title," *J*, 5, ...`

    if st == "webpage" and url:
        ref += f' (URL: {url}, Retrieved on {_fmt_accessed_en(accessed)})'
    return ref + "."


# ── 文献リスト（日本語） ───────────────────────────────────────────────
def _reference_ja(m, accessed):
    st  = m.get("source_type") or "journal"
    ti  = m.get("title") or ""
    j   = m.get("journal") or ""
    pub = m.get("publisher") or ""
    url = m.get("url") or ""
    authors = m.get("authors") or []

    # author: 全員フルネーム・「・」区切り（bibliographyにet-alなし）
    parts = ["・".join(authors) if authors else "不明", _year(m, "ja")]

    # title: 書籍→『』, その他→「」
    parts.append(f"『{ti}』" if st == "book" else f"「{ti}」")

    # container: 論文誌・収録書→『』
    if st in ("journal", "magazine", "newspaper", "chapter", "conference") and j:
        parts.append(f"『{j}』")

    # locators: 第X巻Y号（論文誌のみ）
    if st in ("journal", "magazine"):
        loc = ""
        if m.get("volume"): loc += f"第{m['volume']}巻"
        if m.get("issue"):  loc += f"{m['issue']}号"
        if loc: parts.append(loc)

    if m.get("pages"):
        parts.append(f"pp.{m['pages']}")

    # publisher: 書籍・章・会議録のみ
    if st in ("book", "chapter", "conference") and pub:
        parts.append(pub)

    ref = "、".join(parts)
    if st == "webpage" and url:
        ref += f"（URL：{url}、取得日：{_fmt_accessed_ja(accessed)}）"
    return ref + "."


# ── 公開API ──────────────────────────────────────────────────────────
def fmt_reference(m, lang="en", accessed=None):
    """参考文献リスト形式。accessedはwebpageの取得日（未指定なら今日）"""
    accessed = accessed or datetime.date.today()
    return _reference_ja(m, accessed) if lang == "ja" else _reference_en(m, accessed)
