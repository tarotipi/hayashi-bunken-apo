"""sources.py の回帰テスト（タイトル/サイト名分離・ページ主体情報抽出）。

実行: .venv/bin/python scripts/test_sources.py
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
from sources import _extract_page_signals, _split_title_sitename  # noqa: E402

FAILS = []


def check(label, actual, expected):
    if actual == expected:
        print(f"  ✓ {label}")
    else:
        FAILS.append(label)
        print(f"  ✗ {label}\n      期待: {expected!r}\n      実際: {actual!r}")


print("== タイトル/サイト名の分離 ==")
check("パイプ区切り（現実的な長さ、サイト名は末尾が既定）",
      _split_title_sitename("PNSB hailed for community outreach and disability advocacy program | Phil. Nat. School for the Blind"),
      ("PNSB hailed for community outreach and disability advocacy program", "Phil. Nat. School for the Blind"))
check("ハイフン区切り",
      _split_title_sitename("Article Title - BBC News"), ("Article Title", "BBC News"))
check("og:site_nameヒントでサイト名が先頭側とわかる逆順パターン",
      _split_title_sitename("CNN - Breaking news happened today in the city", "CNN"),
      ("Breaking news happened today in the city", "CNN"))
check("ヒント無し・右が長い説明文で左が短ければ逆順とみなす",
      _split_title_sitename("BBC News - A very long and descriptive article headline about today's events"),
      ("A very long and descriptive article headline about today's events", "BBC News"))
check("区切りなし", _split_title_sitename("普通のタイトルだけ"), ("普通のタイトルだけ", ""))
check("空文字", _split_title_sitename(""), ("", ""))
check("og:site_name一致（ユーザー実例のジャーナル名）",
      _split_title_sitename(
          "Alternative learning system program's implementation landscape of a division in the Philippines"
          " | Cypriot Journal of Educational Sciences",
          "Cypriot Journal of Educational Sciences"),
      ("Alternative learning system program's implementation landscape of a division in the Philippines",
       "Cypriot Journal of Educational Sciences"))

print("== ページ主体情報の抽出（h1優先・サイト名分離） ==")
from bs4 import BeautifulSoup  # noqa: E402

html = """
<html><head><title>PNSB hailed for outreach program | Phil. Nat. School for the Blind</title>
<meta property="og:site_name" content="Phil. Nat. School for the Blind"></head>
<body><h1>PNSB hailed for outreach program</h1><p>本文...</p></body></html>
"""
sig = _extract_page_signals(BeautifulSoup(html, "html.parser"))
check("h1を優先表示", "見出し（記事タイトルはこちらを優先）: PNSB hailed for outreach program" in sig, True)
check("サイト名を別行で提示", "サイト名/運営組織（推定）: Phil. Nat. School for the Blind" in sig, True)
check("h1にサイト名が混入していない",
      "PNSB hailed for outreach program | Phil. Nat. School for the Blind" in sig, False)

html_no_h1 = """
<html><head><title>Some report title | Ministry of Something</title></head>
<body><p>本文...</p></body></html>
"""
sig2 = _extract_page_signals(BeautifulSoup(html_no_h1, "html.parser"))
check("h1が無い場合はタイトルタグからサイト名を除去して使う",
      "タイトル（サイト名を除去済み）: Some report title" in sig2, True)
check("除去したサイト名も併記", "サイト名/運営組織（推定）: Ministry of Something" in sig2, True)

print("== citation_* メタタグからの書誌情報（学術サイトは推測しない） ==")
from sources import detect_pii, extract_citation_meta  # noqa: E402

# PubMed形式（citation_authors がセミコロン区切り・"Mosler HJ" 形式）
pubmed = """
<html><head>
<meta name="citation_title" content="A systematic approach to behavior change">
<meta name="citation_authors" content="Mosler HJ; Contzen N">
<meta name="citation_journal_title" content="International Journal of Environmental Health Research">
<meta name="citation_date" content="2012/05/01">
<meta name="citation_volume" content="22">
<meta name="citation_issue" content="5">
<meta name="citation_firstpage" content="431">
<meta name="citation_lastpage" content="449">
<meta name="citation_doi" content="10.1080/09603123.2011.650156">
</head><body>PubMed</body></html>
"""
cm = extract_citation_meta(BeautifulSoup(pubmed, "html.parser"))
check("著者をサイト名('PubMed')ではなく本当の著者にする",
      cm["authors"], ["Mosler, H. J.", "N. Contzen"])
check("誌名", cm["journal"], "International Journal of Environmental Health Research")
check("発行年（日付から抽出）", cm["year"], "2012")
check("巻・号", (cm["volume"], cm["issue"]), ("22", "5"))
check("ページ範囲", cm["pages"], "431-449")
check("DOI（CrossRefで裏を取るのに使う）", cm["doi"], "10.1080/09603123.2011.650156")
check("種別", cm["source_type"], "journal")

# ScienceDirect/Springer形式（citation_author が複数・"Given Family" 形式）
sd = """
<html><head>
<meta name="citation_title" content="Application of the RANAS model">
<meta name="citation_author" content="Mehdi Mirzaei-Alavijeh">
<meta name="citation_author" content="Hans-Joachim Mosler">
<meta name="citation_journal_title" content="Heliyon">
<meta name="citation_publication_date" content="2025">
</head><body>x</body></html>
"""
cm2 = extract_citation_meta(BeautifulSoup(sd, "html.parser"))
check("citation_author 複数形式",
      cm2["authors"], ["Mirzaei-Alavijeh, M.", "H.-J. Mosler"])
check("複合名のイニシャルはハイフンを保つ（Hans-Joachim → H.-J.）",
      cm2["authors"][1], "H.-J. Mosler")

check("タイトルか著者が欠けたら採用しない（Geminiに任せる）",
      extract_citation_meta(BeautifulSoup(
          '<html><head><meta name="citation_title" content="T"></head></html>',
          "html.parser")), {})

print("== ScienceDirectのPII検出（403でもCrossRef経由で解決できる） ==")
check("PIIを取り出す",
      detect_pii("https://www.sciencedirect.com/science/article/pii/S2405844025024776"),
      "S2405844025024776")
check("PIIが無いURL", detect_pii("https://example.org/article/1"), None)

print()
if FAILS:
    print(f"❌ {len(FAILS)}件失敗: {FAILS}")
    sys.exit(1)
print("✅ 全テスト合格")
