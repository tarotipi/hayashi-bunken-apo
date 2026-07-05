"""citations.py の回帰テスト（ゼミ執筆マニュアル準拠版）。

期待値は「林光洋ゼミナール3年次論文執筆マニュアル」pp.6-8 の例文そのもの。
実行: .venv/bin/python scripts/test_citations.py
"""

import datetime
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
from citations import detect_lang, fmt_intext, fmt_reference  # noqa: E402

D = datetime.date(2011, 9, 30)
FAILS = []


def check(label, actual, expected):
    if actual == expected:
        print(f"  ✓ {label}")
    else:
        FAILS.append(label)
        print(f"  ✗ {label}\n      期待: {expected}\n      実際: {actual}")


# ── 本文中引用（日本語論文なので英語文献も日本語約物・マニュアル例1〜9） ──
print("== 本文中引用 ==")
check("例1相当: 1名ja", fmt_intext({"authors": ["斎藤 優"], "year": "1995"}, "ja"),
      "（斎藤、1995年）")
check("例2相当: 2名ja", fmt_intext({"authors": ["大川 一司", "小浜 裕久"], "year": "1993"}, "ja"),
      "（大川・小浜、1993年）")
check("3名以上ja", fmt_intext({"authors": ["山田 太郎", "田中 花子", "鈴木 一"], "year": "2023"}, "ja"),
      "（山田他、2023年）")
check("例3相当: 1名en", fmt_intext({"authors": ["Hirschman, A. O."], "year": "1958"}, "en"),
      "（Hirschman、1958年）")
check("2名en", fmt_intext({"authors": ["Smith, J."], "year": "2023"}, "en") and
      fmt_intext({"authors": ["Smith, J.", "K. Jones"], "year": "2023"}, "en"),
      "（Smith and Jones、2023年）")
check("例8相当: 3名以上en", fmt_intext({"authors": ["Hayashi, M.", "A. Bee", "C. Dee"], "year": "2008"}, "en"),
      "（Hayashi et al.、2008年）")
check("例6相当: 組織著者", fmt_intext({"authors": ["外務省"], "year": "2011"}, "ja"),
      "（外務省、2011年）")
check("例3相当: 組織en", fmt_intext({"authors": ["World Bank"], "year": "1994"}, "en"),
      "（World Bank、1994年）")
check("著者なし→発行組織を採用（Unknown廃止）",
      fmt_intext({"authors": [], "publisher": "JICA", "year": "2020"}, "en"),
      "（JICA、2020年）")

# ── 巻末・日本語（マニュアルの例文そのもの） ──
print("== 巻末参考文献・日本語 ==")
check("秋田1997（雑誌論文）",
      fmt_reference({"authors": ["秋田 隆裕"], "year": "1997",
                     "title": "インドネシア経済の構造変化と成長：1971-1990",
                     "journal": "産業連関：イノベーション& I-O テクニーク",
                     "volume": "7", "issue": "2", "source_type": "journal"}, "ja", D),
      "秋田隆裕、1997年、「インドネシア経済の構造変化と成長：1971-1990」、"
      "『産業連関：イノベーション& I-O テクニーク』、第7巻2号。")
check("大川・小浜1993（書籍・2名）",
      fmt_reference({"authors": ["大川 一司", "小浜 裕久"], "year": "1993",
                     "title": "経済発展論：日本の経験と発展途上国",
                     "publisher": "東洋経済新報社", "source_type": "book"}, "ja", D),
      "大川一司・小浜裕久、1993年、『経済発展論：日本の経験と発展途上国』、東洋経済新報社。")
check("外務省2011（報告書+URL・組織著者と出版社が別）",
      fmt_reference({"authors": ["外務省"], "year": "2011",
                     "title": "2010年版政府開発援助（ODA）白書：日本の国際協力",
                     "publisher": "文化工房", "source_type": "report",
                     "url": "http://www.mofa.go.jp/x.pdf"}, "ja", D),
      "外務省、2011年、『2010年版政府開発援助（ODA）白書：日本の国際協力』、文化工房"
      "（http://www.mofa.go.jp/x.pdf：2011年9月30日取得）。")
check("斎藤1995（書籍・1名）",
      fmt_reference({"authors": ["斎藤 優"], "year": "1995",
                     "title": "国際開発論：開発・平和・環境",
                     "publisher": "有斐閣", "source_type": "book"}, "ja", D),
      "斎藤優、1995年、『国際開発論：開発・平和・環境』、有斐閣。")
check("Webページja（論文型=「」・URL付記）",
      fmt_reference({"authors": [], "publisher": "国際協力機構", "year": "2024",
                     "title": "フィリピンの水衛生事情", "source_type": "webpage",
                     "url": "https://jica.go.jp/x"}, "ja", D),
      "国際協力機構、2024年、「フィリピンの水衛生事情」（https://jica.go.jp/x：2011年9月30日取得）。")

# ── 巻末・英語 ──
print("== 巻末参考文献・英語 ==")
check("雑誌論文（引用符・punctuation-in-quote）",
      fmt_reference({"authors": ["Smith, John A."], "year": "2023", "title": "Title",
                     "journal": "Journal Name", "volume": "5", "issue": "3",
                     "pages": "10-20", "source_type": "journal"}, "en", D),
      'Smith, J. A., 2023, "Title," *Journal Name*, 5, 3, pp.10-20.')
check("Sato1998（本の一章＝引用符+収録書イタリック+出版地:出版社）",
      fmt_reference({"authors": ["Sato, Y."], "year": "1998",
                     "title": "The Machinery Component Industry in Indonesia: Emerging Subcontracting Networks",
                     "journal": "Changing Industrial Structures and Business Strategies in Indonesia",
                     "place": "Tokyo", "publisher": "Institute of Developing Economies",
                     "source_type": "chapter"}, "en", D),
      'Sato, Y., 1998, "The Machinery Component Industry in Indonesia: Emerging Subcontracting Networks," '
      '*Changing Industrial Structures and Business Strategies in Indonesia*, Tokyo: Institute of Developing Economies.')
check("JICA2005（報告書＝イタリック+出版地:出版社+URL、組織名は変形しない）",
      fmt_reference({"authors": ["Japan International Cooperation Agency"], "year": "2005",
                     "title": "Bannin no tame no Kyouiku heno Tyousen",
                     "place": "Japan", "publisher": "JICA", "source_type": "report",
                     "url": "http://jica.go.jp/r.pdf"}, "en", datetime.date(2017, 7, 10)),
      "Japan International Cooperation Agency, 2005, *Bannin no tame no Kyouiku heno Tyousen*, "
      "Japan: JICA (http://jica.go.jp/r.pdf) (Retrieved on 10, July, 2017).")
check("本（イタリック・出版地なしなら出版社のみ）",
      fmt_reference({"authors": ["Maruyama, H."], "year": "2013",
                     "title": "Nonformal Kyoiku no Kanousei",
                     "publisher": "Shinhyoron", "source_type": "book"}, "en", D),
      "Maruyama, H., 2013, *Nonformal Kyoiku no Kanousei*, Shinhyoron.")
check("著者なしWebページ→発行組織を著者に（重複させない）",
      fmt_reference({"authors": [], "publisher": "World Bank", "year": "2024",
                     "title": "What a Waste", "source_type": "webpage",
                     "url": "https://wb.org/w"}, "en", D),
      'World Bank, 2024, "What a Waste" (https://wb.org/w) (Retrieved on 30, September, 2011).')
check("フルネーム入力のイニシャル化は維持",
      fmt_reference({"authors": ["Vaswani, Ashish", "Noam Shazeer", "Niki Parmar"],
                     "year": "2017", "title": "Attention", "journal": "NeurIPS",
                     "source_type": "journal"}, "en", D),
      'Vaswani, A., N. Shazeer, and N. Parmar, 2017, "Attention," *NeurIPS*.')
check("4名以上はfirst3+et al.",
      fmt_reference({"authors": ["A, B.", "C. D", "E. F", "G. H"], "year": "2020",
                     "title": "T", "journal": "J", "source_type": "journal"}, "en", D),
      'A, B., C. D, E. F, et al., 2020, "T," *J*.')

# ── 言語判定 ──
print("== 言語判定 ==")
check("analysis優先", detect_lang({"title": "English"}, {"language": "ja"}), "ja")
check("日本語文字で判定", detect_lang({"title": "貧困と教育", "authors": []}), "ja")
check("英語", detect_lang({"title": "Poverty and Education", "authors": ["Smith, J."]}), "en")

print()
if FAILS:
    print(f"❌ {len(FAILS)}件失敗: {FAILS}")
    sys.exit(1)
print("✅ 全テスト合格（マニュアル準拠）")
