"""引用フォーマット

【唯一の正】「文献リスト・引用スタイルガイド(暫定版)」2026年5月14日・林光洋
（プロジェクト直下の `参考文献書き方.pdf`）。
これ以前の資料（巻末参考文献について.pdf / 2019マニュアル / 先輩実例 / CSL）は
すべて破棄済み。参照してはいけない。

テストは scripts/test_citations.py。ガイドに載っている例文を1つ残らず
そのまま期待値にしてある（＝ガイドの例を再現できなければテストが落ちる）。

要点:
- 本文中引用はカンマ無し: en (Smith 2020) / ja （山田 2020）＊全角カッコ
- 巻末は「著者, 年, タイトル, …」の半角カンマ区切り（日本語文献も同じ。「年」は付けない）
- 巻号は en「Vol. 190, No. 3」/ ja「第64巻第2号」。片方しか無ければその情報だけ
- ページは「pp. 195-225」（pp. の後に半角スペース）
- イタリックは英語の書籍名・雑誌名のみ（*〜* で表現し、コピー時にフロントがHTML化）
  日本語は『』（書籍・雑誌名）と「」（論文・記事名）
- URLは「インターネット上でのみ取得可能な資料」だけ。書籍・通常のジャーナル論文・
  編書論文には付けない。付ける場合は取得日を併記し、末尾は「).」
- DOIは使わない
- 著者3人までは全員、4人以上は3人＋et al.（ja は「他」）※ユーザー確認済み
"""

import datetime
import re

_JA_RE = re.compile(r"[぀-ヿ㐀-䶿一-鿿]")  # かな・CJK

# 参考文献の書式（source_type）
#   journal        ジャーナル論文
#   book           単著・共著の本
#   chapter        編書論文（本の一章）
#   report         調査報告書
#   working_paper  Working Paper / Discussion Paper
#   thesis         学位論文
#   webpage        Webページ
#   database       オンラインデータベース
#   news           Webニュース
_SOURCE_TYPES = ("journal", "book", "chapter", "report", "working_paper",
                 "thesis", "webpage", "database", "news")

# URLを付ける種別（ガイド1.2(4)「インターネット上でのみ取得可能な資料に限定」）。
# 書籍・通常のジャーナル論文・編書論文には付けない。
_URL_TYPES = ("webpage", "database", "news", "report", "working_paper", "thesis")

# 学位論文の既定表記（meta.series で上書きできる）
_DEFAULT_THESIS = "unpublished PhD Thesis"


# ── 言語判定 ──────────────────────────────────────────────────────────
def detect_lang(meta=None, analysis=None) -> str:
    """Gemini判定（analysis.language）優先、なければ日本語文字の有無で判定"""
    if analysis and analysis.get("language") in ("ja", "en"):
        return analysis["language"]
    m = meta or {}
    sample = (m.get("title") or "") + "".join(m.get("authors") or [])
    return "ja" if _JA_RE.search(sample) else "en"


# ── 組織著者かどうか ──────────────────────────────────────────────────
_ORG_WORDS = {
    "bank", "fund", "agency", "organization", "organisation", "institute",
    "ministry", "bureau", "council", "commission", "nations", "union",
    "center", "centre", "department", "university", "government",
    "association", "foundation", "corporation", "company", "group", "office",
    "programme", "program", "society", "board", "authority", "school", "news",
    "broadcasting", "publishing", "publishers", "press",
    # 法人格（Ranas Ltd. / Springer Nature Inc. 等）
    "inc", "ltd", "llc", "plc", "corp", "gmbh", "co",
}
_INITIAL_RE = re.compile(r"^[A-Za-z]\.?$")


def _is_org(author: str) -> bool:
    """組織名らしい著者（イニシャル化・姓抽出をしない）

    人名として扱うと "The Manila Times" → "Times, T. M." のような
    ひどい参考文献になるので、組織側に倒す判定を厚めにしている。
    """
    author = (author or "").strip()
    if not author:
        return False
    if "," in author:
        return False  # "Last, F." 形式は個人
    words = author.split()
    if any(_INITIAL_RE.match(w) for w in words):
        return False  # イニシャルを含むなら個人（例: P. G. Galleto）
    if len(words) <= 1:
        return True   # 単語1つ（外務省・JICA・ADB・OECD等）
    if words[0].lower() == "the":
        return True   # "The Manila Times" / "The World Bank"（人名は The で始まらない）
    if any(w.lower().strip(".") in _ORG_WORDS for w in words):
        return True   # 組織語を含む（World Bank / BBC News / Ranas Ltd. 等）
    return len(words) >= 4  # 4語以上は組織扱い（個人のフルネームは通常3語まで）


# ── 著者名の整形 ──────────────────────────────────────────────────────
def _split_name_en(author: str):
    """"Vaswani, Ashish" / "Ashish Vaswani" → ("Vaswani", "Ashish")"""
    author = (author or "").strip()
    if "," in author:
        family, given = [s.strip() for s in author.split(",", 1)]
    else:
        parts = author.split()
        family, given = (parts[-1], " ".join(parts[:-1])) if parts else (author, "")
    return family, given


def _initials(given: str) -> str:
    """"Ashish Kumar" → "A. K." / "Hans-Joachim" → "H.-J." / 既にイニシャルならそのまま"""
    out = []
    for w in given.split():
        w = w.strip()
        if not w or not w[0].isalpha():
            continue
        if w.endswith(".") and len(w) <= 2:
            out.append(w)          # 既に "A." 形式
        elif "-" in w:
            out.append("-".join(f"{p[0]}." for p in w.split("-") if p))
        else:
            out.append(f"{w[0]}.")
    return " ".join(out)


def _author_en_first(author: str) -> str:
    """1人目: ファミリーネーム, イニシャル（例: Ho, P. M.）。組織はそのまま"""
    if _is_org(author):
        return (author or "").strip()
    family, given = _split_name_en(author)
    ini = _initials(given)
    return f"{family}, {ini}" if ini else family


def _author_en_rest(author: str) -> str:
    """2人目以降: イニシャル ファミリーネーム（例: C. L. Bryson）。組織はそのまま"""
    if _is_org(author):
        return (author or "").strip()
    family, given = _split_name_en(author)
    ini = _initials(given)
    return f"{ini} {family}" if ini else family


def _surname_en(author: str) -> str:
    """本文中引用で使う姓（組織はフル表記）"""
    if _is_org(author):
        return (author or "").strip()
    return _split_name_en(author)[0]


def _name_ja(author: str) -> str:
    """日本語著者はフルネーム・姓名の間の空白を詰める（例: "速水 佑次郎" → 速水佑次郎）"""
    return (author or "").replace(" ", "").replace("　", "").strip()


def _surname_ja(author: str) -> str:
    """本文中引用で使う姓。"速水 佑次郎" → 速水 / 空白が無ければ全体（組織名など）"""
    author = (author or "").strip()
    if "," in author:
        return author.split(",")[0].strip()
    parts = author.replace("　", " ").split()
    return parts[0] if len(parts) > 1 else author


# ── 著者列（巻末） ────────────────────────────────────────────────────
# 3人までは全員、4人以上は3人＋et al.（ユーザー確認済み。ガイドは本文中引用のみ規定）
_MAX_LISTED = 3


def _authors_en_bib(authors) -> str:
    a = [_author_en_first(x) if i == 0 else _author_en_rest(x)
         for i, x in enumerate(authors)]
    if len(a) == 1:
        return a[0]
    if len(a) <= _MAX_LISTED:
        return f"{', '.join(a[:-1])} and {a[-1]}"
    head = a[:_MAX_LISTED]
    return f"{', '.join(head[:-1])} and {head[-1]} et al."


def _authors_ja_bib(authors) -> str:
    a = [_name_ja(x) for x in authors]
    if len(a) <= _MAX_LISTED:
        return "・".join(a)
    return "・".join(a[:_MAX_LISTED]) + "他"


def _org_author(m) -> str:
    """個人著者が無い場合の代役: 発行組織名"""
    return (m.get("publisher") or "").strip() or (m.get("journal") or "").strip()


def _author_part(m, lang) -> str:
    authors = [a for a in (m.get("authors") or []) if (a or "").strip()]
    if not authors:
        return _org_author(m)
    return _authors_ja_bib(authors) if lang == "ja" else _authors_en_bib(authors)


# ── 本文中引用 ────────────────────────────────────────────────────────
def _intext_name(m, lang) -> str:
    authors = [a for a in (m.get("authors") or []) if (a or "").strip()]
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


def _year(m) -> str:
    y = str(m.get("year") or "").strip()
    return y or ("年不詳" if _JA_RE.search(str(m.get("title") or "")) else "n.d.")


def fmt_intext(m, lang="en", pages=None):
    """カッコ内引用（カンマ無し）: en (Smith 2020) / ja （山田 2020）
    ページを指定すると (Smith 2020: 15) / （山田 2020: 15）"""
    name = _intext_name(m, lang)
    body = f"{name} {_year(m)}" + (f": {pages}" if pages else "")
    return f"（{body}）" if lang == "ja" else f"({body})"


def fmt_intext_narrative(m, lang="en"):
    """文中に組み込む形: en Smith (2020) / ja 速水（1995）"""
    name = _intext_name(m, lang)
    return f"{name}（{_year(m)}）" if lang == "ja" else f"{name} ({_year(m)})"


# ── 取得日 ────────────────────────────────────────────────────────────
def _retrieved(d: datetime.date, lang: str) -> str:
    if lang == "ja":
        return f"{d.year}年{d.month}月{d.day}日取得"
    return f"Retrieved on {d.day} {d.strftime('%B')} {d.year}"


def _url_block(m, lang, accessed) -> str:
    return f"({m['url']}: {_retrieved(accessed, lang)})"


# ── セグメントの組み立て ──────────────────────────────────────────────
# ("p", s) そのまま / ("a", s) 論文・記事名（en: "s," ja: 「s」）
# ("b", s) 書籍・雑誌名（en: *s* イタリック ja: 『s』）
def _render(segs, lang) -> str:
    """セグメントを「, 」で連結。英語の論文名は閉じ引用符の内側にカンマを入れる
    （例: "Trust and Growth," *Journal…* ／ 最後に来るときはカンマ無し）"""
    segs = [(k, str(s).strip()) for k, s in segs if str(s or "").strip()]
    out = ""
    for i, (kind, s) in enumerate(segs):
        last = i == len(segs) - 1
        if i:
            prev = segs[i - 1][0]
            # 英語の論文名は既にカンマを引用符の中に持っているので半角スペースだけ
            out += " " if (lang == "en" and prev == "a") else ", "
        if kind == "a":
            out += (f'"{s}"' if last else f'"{s},"') if lang == "en" else f"「{s}」"
        elif kind == "b":
            out += f"*{s}*" if lang == "en" else f"『{s}』"
        else:
            out += s
    return out + ("" if out.endswith(".") else ".")


def _place_pub(m, lang) -> str:
    """出版地: 出版社（例: New York: Oxford University Press / 東京: 創文社）"""
    place = (m.get("place") or "").strip()
    pub = (m.get("publisher") or "").strip()
    if place and pub:
        return f"{place}: {pub}"
    return pub or place


def _volume_issue(m, lang) -> list:
    """en: [Vol. 190, No. 3] / ja: [第64巻第2号]。片方しか無ければその情報だけ"""
    vol = str(m.get("volume") or "").strip()
    iss = str(m.get("issue") or "").strip()
    if lang == "ja":
        s = (f"第{vol}巻" if vol else "") + (f"第{iss}号" if iss else "")
        return [("p", s)] if s else []
    segs = []
    if vol:
        segs.append(("p", f"Vol. {vol}"))
    if iss:
        segs.append(("p", f"No. {iss}"))
    return segs


def _pages(m) -> list:
    p = str(m.get("pages") or "").strip()
    return [("p", f"pp. {p}")] if p else []


def _editor_seg(m, lang):
    """編書論文の「in Editor, A. A. (ed.), *Book*」/「絵所秀紀編『開発の政治経済学』」"""
    ed = (m.get("editor") or "").strip()
    book = (m.get("journal") or "").strip()  # 収録書名は journal 列に入れる
    if lang == "ja":
        if ed and book:
            return [("p", f"{_name_ja(ed)}編『{book}』")]
        if book:
            return [("b", book)]
        return []
    segs = []
    if ed:
        segs.append(("p", f"{_author_en_first(ed)} (ed.)"))
    if book:
        segs.append(("b", book))
    return segs


def _segments(m, lang, accessed, force_url=False):
    st = m.get("source_type") or "journal"
    if st not in _SOURCE_TYPES:
        st = "journal"
    ti = (m.get("title") or "").strip()
    series = (m.get("series") or "").strip()
    place_pub = _place_pub(m, lang)

    segs = [("p", _author_part(m, lang)), ("p", _year(m))]

    if st == "journal":
        segs += [("a", ti), ("b", (m.get("journal") or "").strip())]
        segs += _volume_issue(m, lang) + _pages(m)
    elif st == "book":
        segs += [("b", ti), ("p", place_pub)]
    elif st == "chapter":
        segs += [("a", ti)] + _editor_seg_with_in(m, lang)
        segs += [("p", place_pub)] + _pages(m)
    elif st == "report":
        segs += [("b", ti), ("p", place_pub)]
    elif st == "working_paper":
        segs += [("b", ti), ("p", series), ("p", place_pub)]
    elif st == "thesis":
        segs += [("b", ti), ("p", series or _DEFAULT_THESIS), ("p", place_pub)]
    elif st == "database":
        # en はイタリック、ja は「」（ガイドの例: World Development Indicators / 「e-Stat」）
        segs += [("b", ti)] if lang == "en" else [("a", ti)]
    else:  # webpage / news
        segs += [("a", ti)]

    if m.get("url") and (force_url or st in _URL_TYPES):
        segs.append(("p", _url_block(m, lang, accessed)))
    return segs


def _editor_seg_with_in(m, lang):
    """英語の編書論文は「in Editor, A. A. (ed.)」と "in" を付ける"""
    segs = _editor_seg(m, lang)
    if lang == "en" and segs and segs[0][0] == "p":
        segs[0] = ("p", f"in {segs[0][1]}")
    return segs


# ── 公開API ──────────────────────────────────────────────────────────
def fmt_reference(m, lang="en", accessed=None):
    """文献リスト1件分（1行。URLも同じ行に入る）"""
    accessed = accessed or datetime.date.today()
    return _render(_segments(m, lang, accessed), lang)


def fmt_reference_url(m, lang="en", accessed=None):
    """URLを付けた版。標準形式が既にURLを含む場合・URLが無い場合は None
    （ガイドは書籍や通常のジャーナル論文にURLを付けないが、Web上でしか
      入手できない場合に切り替えられるよう用意しておく）"""
    if not m.get("url"):
        return None
    st = m.get("source_type") or "journal"
    if st in _URL_TYPES:
        return None  # 標準形式に既にURLが入っている
    accessed = accessed or datetime.date.today()
    return _render(_segments(m, lang, accessed, force_url=True), lang)
