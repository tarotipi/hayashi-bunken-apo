"""引用フォーマット（app.pyから挙動不変で移植）

フェーズ3でCSLファイル（custom-style-en.csl / custom-style-ja.csl）準拠の
本実装に置き換える予定。それまでは既存の簡易フォーマットを維持する。
"""

import datetime


def fmt_authors(authors):
    if not authors: return "Unknown"
    if len(authors) == 1: return authors[0]
    if len(authors) == 2: return f"{authors[0]}, and {authors[1]}"
    if len(authors) == 3: return f"{authors[0]}, {authors[1]}, and {authors[2]}"
    return f"{authors[0]}, {authors[1]}, {authors[2]}, et al."


def fmt_intext(m):
    authors = m.get("authors") or []
    year = m.get("year") or ""
    if not authors: return f"(Unknown, {year})"
    last = authors[0].split(",")[0].strip()
    if len(authors) == 1: return f"({last}, {year})"
    if len(authors) == 2:
        second = authors[1].strip().split()[-1]
        return f"({last} & {second}, {year})"
    return f"({last} et al., {year})"


def fmt_reference(m):
    a   = fmt_authors(m.get("authors") or [])
    yr  = m.get("year") or ""
    ti  = m.get("title") or ""
    st  = m.get("source_type") or "journal"
    j   = m.get("journal") or ""
    vol = m.get("volume") or ""
    iss = m.get("issue") or ""
    pp  = m.get("pages") or ""
    pub = m.get("publisher") or ""
    url = m.get("url") or ""

    if st == "journal":
        ref = f'{a}, {yr}, "{ti}," *{j}*'
        if vol: ref += f", {vol}"
        if iss: ref += f", {iss}"
        if pp:  ref += f", pp.{pp}"
        return ref + "."
    if st == "book":
        return f'{a}, {yr}, "{ti}," {pub}.'
    if st in ("chapter", "conference"):
        ref = f'{a}, {yr}, "{ti}," *{j or pub}*'
        if pp: ref += f", pp.{pp}"
        return ref + "."
    # webpage
    today = datetime.date.today().strftime("%B %d, %Y")
    return f'{a}, {yr}, "{ti}" (URL: {url}, Retrieved on {today}).'
