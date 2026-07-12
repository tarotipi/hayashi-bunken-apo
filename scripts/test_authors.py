"""著者を絶対に空にしない仕組みのテスト（APIコール無し）。

著者が空のままだと巻末が「2023, "タイトル"」と年から始まる不完全な参考文献になる。
実際に RANAS のファクトシート（中身が画像のPDF）でこれが起きたのが発端。

実行: .venv/bin/python scripts/test_authors.py
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

import citations  # noqa: E402
import sources  # noqa: E402
from gemini import ensure_authors, has_authors  # noqa: E402

FAILS = []


def check(label, actual, expected):
    if actual == expected:
        print(f"  ✓ {label}")
    else:
        FAILS.append(label)
        print(f"  ✗ {label}\n      期待: {expected!r}\n      実際: {actual!r}")


print("== 画像主体のPDF判定（テキストが取れていない＝PDF本体をGeminiに渡す） ==")
check("RANASファクトシート相当（79文字）", sources.is_text_poor("METHODS FACT SHEET 1 - RANAS APPROACH\nDATA-DRIVEN BEHAVIOUR CHANGE\nAPRIL 2023"), True)
check("空", sources.is_text_poor(""), True)
check("普通の論文（十分な本文）", sources.is_text_poor("あ" * 500), False)

print("== 著者が空なら発行組織で必ず埋める（APIコール無し） ==")
m = ensure_authors({"title": "Fact Sheet", "publisher": "RANAS"})
check("publisherを著者に採用", m["authors"], ["RANAS"])
check("推定なので未確認マークが付く", m["_uncertain"], ["authors"])

m = ensure_authors({"title": "X", "journal": "BMC Public Health"})
check("publisherが無ければjournal", m["authors"], ["BMC Public Health"])

site = ("【ページの主体情報】\n見出し: Urban Health\n"
        "サイト名/運営組織（推定）: World Health Organization\n本文...")
m = ensure_authors({"title": "Urban Health"}, site)
check("HTMLのサイト名/運営組織を著者に採用", m["authors"], ["World Health Organization"])

m = ensure_authors({"title": "X", "authors": ["Ho, P. M."], "publisher": "Elsevier"})
check("既に著者があれば触らない", m["authors"], ["Ho, P. M."])
check("既に著者があれば未確認にしない", m.get("_uncertain"), None)

m = ensure_authors({"title": "X", "authors": ["Unknown"], "publisher": "RANAS"})
check('"Unknown"は著者とみなさず組織で埋め直す', m["authors"], ["RANAS"])

check("手がかりゼロなら空のまま（呼び出し側が再問い合わせする）",
      has_authors(ensure_authors({"title": "X"})), False)

print("== 著者が入れば参考文献が年から始まらない ==")
broken = {"title": "RANAS APPROACH DATA-DRIVEN BEHAVIOUR CHANGE", "year": "2023",
          "source_type": "report"}
check("修正前（著者なし）は年から始まってしまう",
      citations.fmt_reference(broken, "en").startswith("2023,"), True)
fixed = ensure_authors({**broken, "publisher": "RANAS", "place": "Zurich"})
check("修正後は著者から始まる（調査報告書の書式）",
      citations.fmt_reference(fixed, "en"),
      "RANAS, 2023, *RANAS APPROACH DATA-DRIVEN BEHAVIOUR CHANGE*, Zurich: RANAS.")

print("== PDF直アップ時、推測されたトップページURLは捨てる ==")
check("組織トップページ", sources.is_homepage_url("https://www.ranas.ch/"), True)
check("スラッシュ無しのトップページ", sources.is_homepage_url("https://ranas.ch"), True)
check("文書ページは残す", sources.is_homepage_url("https://ranas.ch/projects/waste/"), False)
check("PDF直リンクは残す", sources.is_homepage_url("https://fao.org/4/j0243m.pdf"), False)
check("クエリ付きは残す", sources.is_homepage_url("https://example.org/?id=12"), False)
check("空文字", sources.is_homepage_url(""), False)

print()
if FAILS:
    print(f"❌ {len(FAILS)}件失敗: {FAILS}")
    sys.exit(1)
print("✅ 著者保証まわり 全テスト合格")
