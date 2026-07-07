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

print()
if FAILS:
    print(f"❌ {len(FAILS)}件失敗: {FAILS}")
    sys.exit(1)
print("✅ 全テスト合格")
