"""引用フォーマット（2026年版レギュレーション準拠）

根拠（優先順）:
1. 「巻末参考文献について.pdf」（2026-04-13、上村・菅野・北村・杉本）← 最新レギュ・最優先
2. 「林光洋ゼミナール3年次論文執筆マニュアル」（2019-11-11）← 本文中引用・書籍の『』など補完
3. 「2025年度 先輩方の論文の参考文献.pdf」← 実例参照（矛盾時はレギュ優先。ユーザー確認済み）

テストは scripts/test_citations.py（レギュの例文そのものが期待値）。

主なルール:
- 本文中引用: 日本語文献=（斎藤、1995年）全角約物 ／ 英語文献=(Ho, 2021) 半角約物・年なし
- 地の文引用（narrative）: ja「斎藤（1995年）」/ en「Aniasco(2024)」
- 巻末ja: 読点区切り・「YYYY年」・巻号は「第X巻、Y号」・末尾は半角ピリオド
- 巻末en: "Title," + *Journal*(イタリック) + Volume X, Issue Y, pp.A-B.
  著者: 1人「Ho, P. M.」/ 2人「A and B.」(カンマ無し) / 3人「A, B. and C.」/ 4人以上「A, B. and C *et al.*」
  ※レギュのB/C/D例の通り、2人目以降の個人著者はファミリーネームの後にピリオド
    （直後に et al. が続く著者と組織名には付けない）
- Web資料（パターン②）: タイトルの後で必ず改行し（URL：取得日）を付ける
- 個人著者が無い場合は発行組織名を著者に（Unknown/不明は出力しない）
- イタリックは *〜* で表現（コピー時にフロントがHTML化/アスタリスク除去する）
"""

import datetime
import re

_JA_RE = re.compile(r"[぀-ヿ㐀-䶿一-鿿]")  # かな・CJK

_BOOKLIKE = ("book",)  # 『』/イタリックで扱う種別（実書籍のみ。report/webpageは引用符）


# ── 言語判定 ──────────────────────────────────────────────────────────
def detect_lang(meta=None, analysis=None) -> str:
    """Gemini判定（analysis.language）優先、なければ日本語文字の有無で判定"""
    if analysis and analysis.get("language") in ("ja", "en"):
        return analysis["language"]
    m = meta or {}
    sample = (m.get("title") or "") + "".join(m.get("authors") or [])
    return "ja" if _JA_RE.search(sample) else "en"


# ── 共通ヘルパー ──────────────────────────────────────────────────────
_ORG_WORDS = {
    "bank", "fund", "agency", "organization", "organisation", "institute",
    "ministry", "bureau", "council", "commission", "nations", "union",
    "center", "centre", "department", "university", "government",
    "association", "foundation", "corporation", "company", "group", "office",
    "programme", "program", "society", "board", "authority", "school",
}


_INITIAL_RE = re.compile(r"^[A-Za-z]\.?$")


def _is_org(author: str) -> bool:
    """組織名らしい著者（イニシャル化・姓抽出をしない）"""
    author = (author or "").strip()
    if not author:
        return False
    if "," in author:
        return False  # "Last, F." 形式は個人
    words = author.split()
    if any(_INITIAL_RE.match(w) for w in words):
        return False  # イニシャル（"P." など）を含むなら個人（例: P. G. Galleto）
    if len(words) <= 1:
        return True   # 単語1つ（外務省・JICA・OECD等）
    if any(w.lower().strip(".") in _ORG_WORDS for w in words):
        return True   # 組織語を含む（World Bank / Department of Education 等）
    return len(words) >= 4  # 4語以上は組織扱い（個人名は通常3語まで→フルネーム誤判定を回避）


def _surname_en(author: str) -> str:
    author = (author or "").strip()
    if _is_org(author):
        return author
    if "," in author:
        return author.split(",")[0].strip()
    parts = author.split()
    return parts[-1] if parts else author


def _surname_ja(author: str) -> str:
    author = (author or "").strip()
    if "," in author:
        return author.split(",")[0].strip()
    parts = author.split()
    return parts[0] if parts else author


def _org_author(m) -> str:
    """個人著者が無い場合の代役: 発行組織名"""
    return (m.get("publisher") or "").strip() or (m.get("journal") or "").strip()


def _year_ja(m) -> str:
    return f"{m['year']}年" if m.get("year") else "年不詳"


def _year_en(m) -> str:
    return str(m["year"]) if m.get("year") else "n.d."


def _intext_name(m, lang):
    """本文中引用・地の文引用で使う著者名部分"""
    authors = m.get("authors") or []
    if not authors:
        return _org_author(m) or (m.get("title") or "")[:12]
    if lang == "ja":
        names = [_surname_ja(a) for a in authors]
        if len(names) == 1:
            return names[0]
        if len(names) == 2:
            return f"{names[0]}・{names[1]}"
        return f"{names[0]}他"
    names = [_surname_en(a) for a in authors]
    if len(names) == 1:
        return names[0]
    if len(names) == 2:
        return f"{names[0]} and {names[1]}"
    return f"{names[0]} et al."


# ── 本文中引用 ────────────────────────────────────────────────────────
def fmt_intext(m, lang="en"):
    """カッコ引用: ja（斎藤、1995年） / en (Ho, 2021)"""
    name = _intext_name(m, lang)
    if lang == "ja":
        return f"（{name}、{_year_ja(m)}）"
    return f"({name}, {_year_en(m)})"


def fmt_intext_narrative(m, lang="en"):
    """地の文引用（サブ形式）: ja「斎藤（1995年）によると」/ en「Aniasco(2024)によると」"""
    name = _intext_name(m, lang)
    if lang == "ja":
        return f"{name}（{_year_ja(m)}）"
    return f"{name}({_year_en(m)})"


# ── 著者列（巻末・英語） レギュのA〜D規則 ─────────────────────────────
def _initialize_en(author: str, invert: bool) -> str:
    """名をイニシャル化。"Noam Shazeer"→"N. Shazeer" / "Vaswani, Ashish"→"Vaswani, A."
    組織名はそのまま"""
    author = (author or "").strip()
    if _is_org(author):
        return author
    if "," in author:
        family, given = [s.strip() for s in author.split(",", 1)]
    else:
        parts = author.split()
        family, given = parts[-1], " ".join(parts[:-1])
    initials = " ".join(f"{w[0]}." for w in given.split() if w and w[0].isalpha())
    if not initials:
        return family
    return f"{family}, {initials}" if invert else f"{initials} {family}"


def _dot(name: str) -> str:
    """2人目以降の個人著者は末尾にピリオド（レギュB/C/D例: C. L. Bryson.）。
    組織名・既にピリオドで終わる名前には付けない"""
    if _is_org(name) or name.endswith("."):
        return name
    return name + "."


def _authors_en_bib(authors):
    """1人: Ho, P. M. / 2人: A and B. / 3人: A, B. and C. / 4人以上: A, B. and C *et al.*
    （et al. が直後に続く著者にはピリオドを付けない: レギュD例）"""
    a = [_initialize_en(x, invert=(i == 0)) for i, x in enumerate(authors)]
    if len(a) == 1:
        return a[0]
    if len(a) == 2:
        return f"{a[0]} and {_dot(a[1])}"
    if len(a) == 3:
        return f"{a[0]}, {_dot(a[1])} and {_dot(a[2])}"
    return f"{a[0]}, {_dot(a[1])} and {a[2]} *et al.*"


def _authors_ja_bib(authors):
    """全員フルネーム・「・」区切り・姓名の空白なし"""
    return "・".join(a.replace(" ", "").replace("　", "") for a in authors)


def _finish(ref: str) -> str:
    """末尾に半角ピリオド。既にピリオドで終わる場合は重ねない（"Ranas Ltd.." 防止）"""
    return ref if ref.endswith(".") else ref + "."


# ── 取得日 ────────────────────────────────────────────────────────────
def _retrieved_ja(d: datetime.date) -> str:
    return f"{d.year}年{d.month}月{d.day}日取得"


def _retrieved_en(d: datetime.date) -> str:
    return f"Retrieved on {d.day} {d.strftime('%B')} {d.year}"


# ── 巻末・パターン②（URLをもって参照するWeb資料） ─────────────────────
def _pattern2_ja(author_part, m, accessed):
    ti = m.get("title") or ""
    head = "、".join(p for p in (author_part, _year_ja(m)) if p)
    return (f"{head}、「{ti}」\n"
            f"（{m.get('url') or ''}：{_retrieved_ja(accessed)}）")


def _pattern2_en(author_part, m, accessed):
    ti = m.get("title") or ""
    head = ", ".join(p for p in (author_part, _year_en(m)) if p)
    return (f'{head}, "{ti}"\n'
            f"({m.get('url') or ''}: {_retrieved_en(accessed)})")


# ── 巻末・日本語 ──────────────────────────────────────────────────────
def _reference_ja(m, accessed):
    st = m.get("source_type") or "journal"
    ti = m.get("title") or ""
    j = m.get("journal") or ""
    pub = (m.get("publisher") or "").strip()
    url = m.get("url") or ""
    authors = m.get("authors") or []

    author_part = _authors_ja_bib(authors) if authors else (_org_author(m) or "")
    org_as_author = not authors and bool(author_part)

    # Web資料・報告書は「URLがある場合のみ」パターン②（URL有無で書式が反転しないように）
    if url and st in ("webpage", "report"):
        return _pattern2_ja(author_part, m, accessed)

    parts = [p for p in (author_part,) if p]
    parts.append(_year_ja(m))
    parts.append(f"『{ti}』" if st in _BOOKLIKE else f"「{ti}」")

    if st in ("journal", "magazine", "newspaper", "chapter", "conference") and j:
        parts.append(f"『{j}』")

    if st in ("journal", "magazine"):
        if m.get("volume"):
            parts.append(f"第{m['volume']}巻")
        if m.get("issue"):
            parts.append(f"{m['issue']}号")

    if m.get("pages"):
        parts.append(f"pp.{m['pages']}")

    if pub and st in ("book", "report", "webpage", "chapter", "conference"):
        if not (org_as_author and author_part == pub):
            parts.append(pub)

    return _finish("、".join(parts))


# ── 巻末・英語 ────────────────────────────────────────────────────────
def _reference_en(m, accessed):
    st = m.get("source_type") or "journal"
    ti = m.get("title") or ""
    j = m.get("journal") or ""
    pub = (m.get("publisher") or "").strip()
    place = (m.get("place") or "").strip()
    url = m.get("url") or ""
    authors = m.get("authors") or []

    author_part = _authors_en_bib(authors) if authors else (_org_author(m) or "")
    org_as_author = not authors and bool(author_part)

    # Web資料・報告書は「URLがある場合のみ」パターン②（URL有無で書式が反転しないように）
    if url and st in ("webpage", "report"):
        return _pattern2_en(author_part, m, accessed)

    parts = [p for p in (author_part,) if p]
    parts.append(_year_en(m))

    pub_part = "" if (org_as_author and author_part == pub) else pub
    place_pub = f"{place}: {pub_part}" if (place and pub_part) else pub_part

    if st in _BOOKLIKE:
        rest = [x for x in (f"*{ti}*", place_pub) if x]
        return _finish(", ".join(parts + rest))

    # journal / chapter / conference / report / webpage: タイトルは引用符
    rest = []
    if st in ("chapter", "conference"):
        if j:
            rest.append(f"*{j}*")
        if place_pub:
            rest.append(place_pub)
    elif st in ("report", "webpage"):
        # URL無しの報告書・Web資料: 発行組織（出版社）を出典として付す
        if place_pub:
            rest.append(place_pub)
    else:  # journal
        if j:
            rest.append(f"*{j}*")
        if m.get("volume"):
            rest.append(f"Volume {m['volume']}")
        if m.get("issue"):
            rest.append(f"Issue {m['issue']}")
    if m.get("pages"):
        rest.append(f"pp.{m['pages']}")

    title_part = f'"{ti},"' if rest else f'"{ti}"'
    ref = ", ".join(parts) + f", {title_part}" + (f" {', '.join(rest)}" if rest else "")
    return _finish(ref)


# ── 公開API ──────────────────────────────────────────────────────────
def fmt_reference(m, lang="en", accessed=None):
    """参考文献（標準形式）。Web資料・URL付き報告書は自動的にパターン②になる"""
    accessed = accessed or datetime.date.today()
    return _reference_ja(m, accessed) if lang == "ja" else _reference_en(m, accessed)


def fmt_reference_url(m, lang="en", accessed=None):
    """参考文献のURL版（パターン②）。標準形式が既にパターン②なら None
    （雑誌論文などにリンクが付いている場合の切替用）"""
    if not m.get("url"):
        return None
    st = m.get("source_type") or "journal"
    if st in ("webpage", "report"):
        return None  # URL有りのWeb資料・報告書は標準形式が既にパターン②
    accessed = accessed or datetime.date.today()
    authors = m.get("authors") or []
    if lang == "ja":
        author_part = _authors_ja_bib(authors) if authors else (_org_author(m) or "")
        return _pattern2_ja(author_part, m, accessed)
    author_part = _authors_en_bib(authors) if authors else (_org_author(m) or "")
    return _pattern2_en(author_part, m, accessed)
