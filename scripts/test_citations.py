"""citations.py の回帰テスト。期待値は custom-style-en.csl / custom-style-ja.csl の
コメントに書かれた仕様例に基づく。

実行: .venv/bin/python scripts/test_citations.py
"""

import datetime
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
from citations import detect_lang, fmt_intext, fmt_reference  # noqa: E402

D = datetime.date(2026, 7, 4)
FAILS = []


def check(label, actual, expected):
    if actual == expected:
        print(f"  ✓ {label}")
    else:
        FAILS.append(label)
        print(f"  ✗ {label}\n      期待: {expected}\n      実際: {actual}")


# ── 英語 ──────────────────────────────────────────────────────────────
print("== 英語: 本文中引用 (et-al-min=3, and='text') ==")
en1 = {"authors": ["Smith, J. A."], "year": "2023"}
en2 = {"authors": ["Smith, J. A.", "J. B. Jones"], "year": "2023"}
en3 = {"authors": ["Smith, J. A.", "J. B. Jones", "K. C. Brown"], "year": "2023"}
check("1名", fmt_intext(en1, "en"), "(Smith, 2023)")
check("2名", fmt_intext(en2, "en"), "(Smith and Jones, 2023)")
check("3名", fmt_intext(en3, "en"), "(Smith et al., 2023)")
check("年不明", fmt_intext({"authors": ["Smith, J. A."]}, "en"), "(Smith, n.d.)")

print("== 英語: 文献リスト (et-al-min=4 use-first=3, punctuation-in-quote) ==")
jm = {"title": "Title", "journal": "Journal Name", "volume": "5", "issue": "3",
      "pages": "10-20", "year": "2023", "source_type": "journal"}
check("journal 1名",
      fmt_reference({**jm, "authors": ["Smith, J. A."]}, "en", D),
      'Smith, J. A., 2023, "Title," *Journal Name*, 5, 3, pp.10-20.')
check("journal 2名",
      fmt_reference({**jm, "authors": ["Smith, J. A.", "J. B. Jones"]}, "en", D),
      'Smith, J. A., and J. B. Jones, 2023, "Title," *Journal Name*, 5, 3, pp.10-20.')
check("journal 3名",
      fmt_reference({**jm, "authors": ["Smith, J. A.", "J. B. Jones", "K. C. Brown"]}, "en", D),
      'Smith, J. A., J. B. Jones, and K. C. Brown, 2023, "Title," *Journal Name*, 5, 3, pp.10-20.')
check("journal 4名→first3+et al.",
      fmt_reference({**jm, "authors": ["Smith, J. A.", "J. B. Jones", "K. C. Brown", "L. D. White"]}, "en", D),
      'Smith, J. A., J. B. Jones, K. C. Brown, et al., 2023, "Title," *Journal Name*, 5, 3, pp.10-20.')
check("book",
      fmt_reference({"authors": ["Smith, J. A."], "year": "2023", "title": "Title",
                     "publisher": "Publisher", "source_type": "book"}, "en", D),
      'Smith, J. A., 2023, "Title," Publisher.')
check("chapter（収録書は斜体・出版社は平体）",
      fmt_reference({"authors": ["Smith, J. A."], "year": "2023", "title": "Chapter Title",
                     "journal": "Book Title", "publisher": "Pub", "pages": "10-20",
                     "source_type": "chapter"}, "en", D),
      'Smith, J. A., 2023, "Chapter Title," *Book Title*, Pub, pp.10-20.')
check("webpage（タイトル末尾はカンマ無し・URL付記）",
      fmt_reference({"authors": ["Smith, J. A."], "year": "2023", "title": "Title",
                     "url": "https://example.com", "source_type": "webpage"}, "en", D),
      'Smith, J. A., 2023, "Title" (URL: https://example.com, Retrieved on July 4, 2026).')
check("フルネーム入力をイニシャル化（initialize-with相当）",
      fmt_reference({**jm, "authors": ["Vaswani, Ashish", "Noam Shazeer", "Niki Parmar"]}, "en", D),
      'Vaswani, A., N. Shazeer, and N. Parmar, 2023, "Title," *Journal Name*, 5, 3, pp.10-20.')
check("組織名著者はそのまま",
      fmt_reference({**jm, "authors": ["RANAS"]}, "en", D),
      'RANAS, 2023, "Title," *Journal Name*, 5, 3, pp.10-20.')

# ── 日本語 ────────────────────────────────────────────────────────────
print("== 日本語: 本文中引用 (et-al-min=3, ・区切り, 「 他」) ==")
ja1 = {"authors": ["山田 太郎"], "year": "2023"}
ja2 = {"authors": ["山田 太郎", "田中 花子"], "year": "2023"}
ja3 = {"authors": ["山田 太郎", "田中 花子", "鈴木 一郎"], "year": "2023"}
check("1名", fmt_intext(ja1, "ja"), "（山田 2023）")
check("2名", fmt_intext(ja2, "ja"), "（山田・田中 2023）")
check("3名", fmt_intext(ja3, "ja"), "（山田 他 2023）")

print("== 日本語: 文献リスト (全員列挙・「、」区切り) ==")
check("journal",
      fmt_reference({"authors": ["山田 太郎", "鈴木 花子"], "year": "2023", "title": "タイトル",
                     "journal": "雑誌名", "volume": "5", "issue": "3", "pages": "10-20",
                     "source_type": "journal"}, "ja", D),
      "山田 太郎・鈴木 花子、2023、「タイトル」、『雑誌名』、第5巻3号、pp.10-20.")
check("journal 3名は全員列挙（bibliographyにet-alなし）",
      fmt_reference({"authors": ["山田 太郎", "鈴木 花子", "佐藤 次郎"], "year": "2023",
                     "title": "題", "journal": "誌", "source_type": "journal"}, "ja", D),
      "山田 太郎・鈴木 花子・佐藤 次郎、2023、「題」、『誌』.")
check("book（題は『』）",
      fmt_reference({"authors": ["山田 太郎"], "year": "2023", "title": "書名",
                     "publisher": "出版社", "source_type": "book"}, "ja", D),
      "山田 太郎、2023、『書名』、出版社.")
check("webpage",
      fmt_reference({"authors": ["山田 太郎"], "year": "2023", "title": "タイトル",
                     "url": "https://example.com", "source_type": "webpage"}, "ja", D),
      "山田 太郎、2023、「タイトル」（URL：https://example.com、取得日：2026年7月4日）.")
check("年不詳",
      fmt_intext({"authors": ["山田 太郎"]}, "ja"), "（山田 年不詳）")

# ── 言語判定 ──────────────────────────────────────────────────────────
print("== 言語判定 ==")
check("analysis優先", detect_lang({"title": "English"}, {"language": "ja"}), "ja")
check("日本語文字で判定", detect_lang({"title": "貧困と教育", "authors": []}), "ja")
check("英語", detect_lang({"title": "Poverty and Education", "authors": ["Smith, J."]}), "en")

print()
if FAILS:
    print(f"❌ {len(FAILS)}件失敗: {FAILS}")
    sys.exit(1)
print("✅ 全テスト合格")
