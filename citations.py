"""引用フォーマット（ゼミ執筆マニュアル準拠・2026-07改訂）

根拠: 「林光洋ゼミナール3年次論文執筆マニュアル」（2019-11-11版）pp.6-8。
旧 custom-style-*.csl 準拠実装をマニュアル準拠に置き換えた（マニュアルが正）。
テストは scripts/test_citations.py（マニュアルの例文そのものを期待値にしている）。

主なルール:
- 本文中引用: 論文本文が日本語のため、英語文献も日本語の約物で統一（マニュアル例3・7・8）
  （斎藤、1995年）（大川・小浜、1993年）（山田他、2023年）
  （Hirschman、1958年）（Smith and Jones、2023年）（Hayashi et al.、2008年）
- 巻末・日本語: 読点区切り・「YYYY年」・文末「。」・姓名の空白なし（例: 秋田隆裕）
- 巻末・英語: 報告書・本→イタリック(*Title*)+出版地:出版社、論文・章→"Title,"引用符
- 個人著者が見つからない場合は発行組織名を著者として使う（マニュアル例6「外務省」）。
  "Unknown"・「不明」は出力しない
- source_type "report"（白書・年次報告・データベース等）は本と同じ扱い（『』/イタリック）
"""

import datetime
import re

_JA_RE = re.compile(r"[぀-ヿ㐀-䶿一-鿿]")  # かな・CJK

# 『』/イタリックで扱う種別（報告書・本）。それ以外の題は「」/引用符
_BOOKLIKE = ("book", "report")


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
    "programme", "program", "society", "board", "authority",
}


def _is_org(author: str) -> bool:
    """組織名らしい著者（イニシャル化・姓抽出をしない）"""
    author = (author or "").strip()
    if "," in author:
        return False  # "Last, F." 形式は個人
    words = author.split()
    if len(words) <= 1:
        return True   # 単語1つ（外務省・JICA・OECD等）
    if len(words) >= 3:
        return True   # 3語以上は組織とみなす（World Health Organization等）
    return words[-1].lower().strip(".") in _ORG_WORDS  # "World Bank" 等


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
    """個人著者が無い場合の代役: 発行組織名（マニュアル例6の運用）"""
    return (m.get("publisher") or "").strip() or (m.get("journal") or "").strip()


def _year_ja(m) -> str:
    return f"{m['year']}年" if m.get("year") else "年不詳"


def _year_en(m) -> str:
    return str(m["year"]) if m.get("year") else "n.d."


# ── 本文中引用（日本語論文なので約物は常に日本語） ─────────────────────
def fmt_intext(m, lang="en"):
    authors = m.get("authors") or []
    yr = _year_ja(m) if lang == "ja" else (f"{m['year']}年" if m.get("year") else "年不詳")

    if not authors:
        name = _org_author(m) or (m.get("title") or "")[:12]
        return f"（{name}、{yr}）"

    if lang == "ja":
        names = [_surname_ja(a) for a in authors]
        if len(names) == 1:
            name = names[0]
        elif len(names) == 2:
            name = f"{names[0]}・{names[1]}"
        else:
            name = f"{names[0]}他"
    else:
        names = [_surname_en(a) for a in authors]
        if len(names) == 1:
            name = names[0]
        elif len(names) == 2:
            name = f"{names[0]} and {names[1]}"
        else:
            name = f"{names[0]} et al."
    return f"（{name}、{yr}）"


# ── 巻末・英語 ────────────────────────────────────────────────────────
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


def _authors_en_bib(authors):
    a = [_initialize_en(x, invert=(i == 0)) for i, x in enumerate(authors)]
    if len(a) == 1:
        return a[0]
    if len(a) == 2:
        return f"{a[0]}, and {a[1]}"
    if len(a) == 3:
        return f"{a[0]}, {a[1]}, and {a[2]}"
    return f"{a[0]}, {a[1]}, {a[2]}, et al."


def _retrieved_en(d: datetime.date) -> str:
    # マニュアルの形式: (Retrieved on 10, July, 2017)
    return f"(Retrieved on {d.day}, {d.strftime('%B')}, {d.year})"


def _reference_en(m, accessed):
    st = m.get("source_type") or "journal"
    ti = m.get("title") or ""
    j = m.get("journal") or ""
    pub = (m.get("publisher") or "").strip()
    place = (m.get("place") or "").strip()
    url = m.get("url") or ""

    authors = m.get("authors") or []
    author_part = _authors_en_bib(authors) if authors else (_org_author(m) or None)
    org_as_author = not authors and author_part  # 組織を著者に転用した場合、出版社欄での重複を避ける

    parts = []
    if author_part:
        parts.append(author_part)
    parts.append(_year_en(m))

    pub_part = "" if (org_as_author and author_part == pub) else pub
    place_pub = f"{place}: {pub_part}" if (place and pub_part) else pub_part

    if st in _BOOKLIKE:
        # 報告書・本: タイトルはイタリック、出版地: 出版社
        rest = [x for x in (f"*{ti}*", place_pub) if x]
        ref = ", ".join(parts + rest)
    else:
        # 論文・章・Webページ(論文型): タイトルは引用符
        rest = []
        if st in ("chapter", "conference"):
            if j:
                rest.append(f"*{j}*")
            if place_pub:
                rest.append(place_pub)
        elif st == "journal":
            if j:
                rest.append(f"*{j}*")
            if m.get("volume"):
                rest.append(str(m["volume"]))
            if m.get("issue"):
                rest.append(str(m["issue"]))
        else:  # webpage
            if place_pub:
                rest.append(place_pub)
        if m.get("pages"):
            rest.append(f"pp.{m['pages']}")
        title_part = f'"{ti},"' if rest else f'"{ti}"'
        ref = ", ".join(parts) + f", {title_part}" + (f" {', '.join(rest)}" if rest else "")

    if url and st in ("webpage", "report"):
        ref += f" ({url}) {_retrieved_en(accessed)}"
    return ref + "."


# ── 巻末・日本語 ──────────────────────────────────────────────────────
def _reference_ja(m, accessed):
    st = m.get("source_type") or "journal"
    ti = m.get("title") or ""
    j = m.get("journal") or ""
    pub = (m.get("publisher") or "").strip()
    url = m.get("url") or ""
    authors = m.get("authors") or []

    # 姓名の空白なし・「・」区切り（マニュアル例: 大川一司・小浜裕久）
    if authors:
        author_part = "・".join(a.replace(" ", "").replace("　", "") for a in authors)
        org_as_author = False
    else:
        author_part = _org_author(m) or None
        org_as_author = bool(author_part)

    parts = []
    if author_part:
        parts.append(author_part)
    parts.append(_year_ja(m))

    parts.append(f"『{ti}』" if st in _BOOKLIKE else f"「{ti}」")

    if st in ("journal", "magazine", "newspaper", "chapter", "conference") and j:
        parts.append(f"『{j}』")

    if st in ("journal", "magazine"):
        loc = ""
        if m.get("volume"):
            loc += f"第{m['volume']}巻"
        if m.get("issue"):
            loc += f"{m['issue']}号"
        if loc:
            parts.append(loc)

    if m.get("pages"):
        parts.append(f"pp.{m['pages']}")

    if pub and st in ("book", "report", "chapter", "conference"):
        if not (org_as_author and author_part == pub):
            parts.append(pub)

    ref = "、".join(parts)
    if url and st in ("webpage", "report"):
        d = accessed
        ref += f"（{url}：{d.year}年{d.month}月{d.day}日取得）"
    return ref + "。"


# ── 公開API ──────────────────────────────────────────────────────────
def fmt_reference(m, lang="en", accessed=None):
    """参考文献リスト形式。accessedはURL付き文献の取得日（未指定なら今日）"""
    accessed = accessed or datetime.date.today()
    return _reference_ja(m, accessed) if lang == "ja" else _reference_en(m, accessed)
