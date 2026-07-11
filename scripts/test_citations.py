"""citations.py の回帰テスト（2026年版レギュレーション準拠）。

期待値は「巻末参考文献について」（2026-04-13）の例文そのもの＋ユーザー指定の形式。
実行: .venv/bin/python scripts/test_citations.py
"""

import datetime
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
from citations import (detect_lang, fmt_intext, fmt_intext_narrative,  # noqa: E402
                       fmt_reference, fmt_reference_url)

D = datetime.date(2025, 12, 5)
FAILS = []


def check(label, actual, expected):
    if actual == expected:
        print(f"  ✓ {label}")
    else:
        FAILS.append(label)
        print(f"  ✗ {label}\n      期待: {expected!r}\n      実際: {actual!r}")


# ── 本文中引用（ja=全角・年あり / en=半角・年なし） ──
print("== 本文中引用（カッコ） ==")
check("ja 1名", fmt_intext({"authors": ["斎藤 優"], "year": "1995"}, "ja"), "（斎藤、1995年）")
check("ja 2名", fmt_intext({"authors": ["大川 一司", "小浜 裕久"], "year": "1993"}, "ja"),
      "（大川・小浜、1993年）")
check("ja 3名以上", fmt_intext({"authors": ["山田 太郎", "田中 花子", "鈴木 一"], "year": "2023"}, "ja"),
      "（山田他、2023年）")
check("ja 組織", fmt_intext({"authors": ["外務省"], "year": "2011"}, "ja"), "（外務省、2011年）")
check("en 1名（半角・年なし）", fmt_intext({"authors": ["Ho, P. M."], "year": "2021"}, "en"),
      "(Ho, 2021)")
check("en 2名（バグ修正の確認）",
      fmt_intext({"authors": ["Abad, G. R.", "P. G. Galleto"], "year": "2020"}, "en"),
      "(Abad and Galleto, 2020)")
check("en 3名以上", fmt_intext({"authors": ["Ho, P.", "C. Bryson", "J. Rumsfeld"], "year": "2021"}, "en"),
      "(Ho et al., 2021)")
check("en 組織", fmt_intext({"authors": ["World Bank"], "year": "1994"}, "en"), "(World Bank, 1994)")

print("== 地の文引用（サブ形式） ==")
check("ja", fmt_intext_narrative({"authors": ["斎藤 優"], "year": "1995"}, "ja"), "斎藤（1995年）")
check("en", fmt_intext_narrative({"authors": ["Aniasco, J."], "year": "2024"}, "en"), "Aniasco(2024)")
check("en 2名", fmt_intext_narrative({"authors": ["Abad, G.", "P. Galleto"], "year": "2020"}, "en"),
      "Abad and Galleto(2020)")

# ── 巻末・日本語（レギュ例文そのもの） ──
print("== 巻末・日本語 ==")
check("赤松2015（パターン①: 巻号読点区切り・半角ピリオド終わり）",
      fmt_reference({"authors": ["赤松 利恵"], "year": "2015",
                     "title": "「栄養」教育から「食行動」教育へ―体重管理における誘惑場面対策に関する基礎と実践的研究―",
                     "journal": "行動医学研究", "volume": "21", "issue": "2",
                     "pages": "63-68", "source_type": "journal"}, "ja", D),
      "赤松利恵、2015年、「「栄養」教育から「食行動」教育へ―体重管理における誘惑場面対策に関する基礎と実践的研究―」、"
      "『行動医学研究』、第21巻、2号、pp.63-68.")
check("湯面2020（複数著者は全員フルネーム・「・」区切り）",
      fmt_reference({"authors": ["湯面 百希奈", "是兼 有葵", "高木 絢加"], "year": "2020",
                     "title": "栄養の授業実践", "journal": "栄養学雑誌",
                     "volume": "78", "issue": "4", "pages": "152-162",
                     "source_type": "journal"}, "ja", D),
      "湯面百希奈・是兼有葵・高木絢加、2020年、「栄養の授業実践」、『栄養学雑誌』、第78巻、4号、pp.152-162.")
check("農水省2022（パターン②: URL前で改行・（URL：取得日））",
      fmt_reference({"authors": ["農林水産省"], "year": "2022",
                     "title": "令和4年度食料・農業・農村白書", "source_type": "report",
                     "url": "https://www.maff.go.jp/j/wpaper/w_maff/r4/zenbun.html"}, "ja", D),
      "農林水産省、2022年、「令和4年度食料・農業・農村白書」\n"
      "（https://www.maff.go.jp/j/wpaper/w_maff/r4/zenbun.html：2025年12月5日取得）")
check("佐藤2007（書籍は『』・先輩実例準拠）",
      fmt_reference({"authors": ["佐藤 寛"], "year": "2007", "title": "テキスト社会開発",
                     "source_type": "book"}, "ja", D),
      "佐藤寛、2007年、『テキスト社会開発』.")

# ── 巻末・英語（レギュ例文そのもの） ──
print("== 巻末・英語 ==")
check("Claessens2006（Volume/Issue表記・ジャーナルはイタリック）",
      fmt_reference({"authors": ["Claessens, S."], "year": "2006",
                     "title": "Access to Financial Services: A Review of the Issues and Public Policy Objectives",
                     "journal": "The World Bank Research Observer",
                     "volume": "21", "issue": "2", "pages": "207-240",
                     "source_type": "journal"}, "en", D),
      'Claessens, S., 2006, "Access to Financial Services: A Review of the Issues and Public Policy Objectives," '
      '*The World Bank Research Observer*, Volume 21, Issue 2, pp.207-240.')
check("ADB2008（パターン②: 改行・Retrieved on 5 December 2025）",
      fmt_reference({"authors": ["ADB"], "year": "2008",
                     "title": "Best Practices in Irrigation and Drainage",
                     "source_type": "report", "url": "https://www.adb.org/x"}, "en", D),
      'ADB, 2008, "Best Practices in Irrigation and Drainage"\n'
      "(https://www.adb.org/x: Retrieved on 5 December 2025)")

jm = {"year": "2021", "title": "Medication adherence", "journal": "Circulation",
      "volume": "119", "issue": "23", "pages": "3028-3035", "source_type": "journal"}
check("著者A（1人）",
      fmt_reference({**jm, "authors": ["Ho, P. M."]}, "en", D),
      'Ho, P. M., 2021, "Medication adherence," *Circulation*, Volume 119, Issue 23, pp.3028-3035.')
check("著者B（2人・andの前カンマなし・2人目は末尾ピリオド）",
      fmt_reference({**jm, "authors": ["Ho, P. M.", "C. L. Bryson"]}, "en", D),
      'Ho, P. M. and C. L. Bryson., 2021, "Medication adherence," *Circulation*, Volume 119, Issue 23, pp.3028-3035.')
check("著者C（3人・2人目以降は末尾ピリオド）",
      fmt_reference({**jm, "authors": ["Ho, P. M.", "C. L. Bryson", "J. S. Rumsfeld"]}, "en", D),
      'Ho, P. M., C. L. Bryson. and J. S. Rumsfeld., 2021, "Medication adherence," *Circulation*, '
      'Volume 119, Issue 23, pp.3028-3035.')
check("著者D（4人以上・et al.イタリック・et al.直前はピリオドなし）",
      fmt_reference({**jm, "authors": ["Ho, P. M.", "C. L. Bryson", "J. S. Rumsfeld", "X. Y"]}, "en", D),
      'Ho, P. M., C. L. Bryson. and J. S. Rumsfeld *et al.*, 2021, "Medication adherence," *Circulation*, '
      'Volume 119, Issue 23, pp.3028-3035.')
check("著者2人目が組織名ならピリオドを付けない",
      fmt_reference({"authors": ["World Health Organization", "World Bank"], "year": "2017",
                     "title": "Tracking Universal Health Coverage: 2017 Global Monitoring Report",
                     "place": "Geneva", "publisher": "WHO", "source_type": "book"}, "en", D),
      "World Health Organization and World Bank, 2017, "
      "*Tracking Universal Health Coverage: 2017 Global Monitoring Report*, Geneva: WHO.")
check("本（イタリック+出版地:出版社）",
      fmt_reference({"authors": ["Maruyama, H."], "year": "2013", "title": "Nonformal Kyoiku",
                     "place": "Tokyo", "publisher": "Shinhyoron", "source_type": "book"}, "en", D),
      "Maruyama, H., 2013, *Nonformal Kyoiku*, Tokyo: Shinhyoron.")

# ── URL版切替（ユーザー指定の2形式） ──
print("== URL版の2形式 ==")
abad = {"authors": ["Abad, G. R.", "P. G. Galleto"], "year": "2020",
        "title": "Alternative learning system program's implementation landscape of a division in the Philippines",
        "journal": "Cypriot Journal of Educational Sciences", "volume": "15", "issue": "5",
        "pages": "1078-1088", "source_type": "journal",
        "url": "https://www.researchgate.net/publication/346575833"}
check("標準形式（一覧のコピーボタンはこちら）",
      fmt_reference(abad, "en", datetime.date(2026, 4, 24)),
      'Abad, G. R. and P. G. Galleto., 2020, "Alternative learning system program\'s implementation landscape '
      'of a division in the Philippines," *Cypriot Journal of Educational Sciences*, Volume 15, Issue 5, pp.1078-1088.')
check("URL版（切替用パターン②）",
      fmt_reference_url(abad, "en", datetime.date(2026, 4, 24)),
      'Abad, G. R. and P. G. Galleto., 2020, "Alternative learning system program\'s implementation landscape '
      'of a division in the Philippines"\n'
      "(https://www.researchgate.net/publication/346575833: Retrieved on 24 April 2026)")
check("WebページはURL版なし（標準が既にパターン②）",
      fmt_reference_url({"authors": ["WHO"], "year": "2025", "title": "Urban Health",
                         "source_type": "webpage", "url": "https://who.int/x"}, "en", D),
      None)
check("URLなしはURL版なし",
      fmt_reference_url({**jm, "authors": ["Ho, P. M."]}, "en", D), None)

# ── 回帰: URL有無で書式が反転しないこと（同一report文献） ──
print("== 回帰: report ±URL の書式一致 ==")
gasp = {"authors": ["Gasperini, Lavinia"], "year": "2003",
        "title": "Education for rural people: a crucial factor for sustainable development",
        "publisher": "Food and Agriculture Organization of the United Nations (FAO)",
        "source_type": "report"}
check("report URL無し（本型にせず引用符＋出版社）",
      fmt_reference(gasp, "en", D),
      'Gasperini, L., 2003, "Education for rural people: a crucial factor for sustainable development," '
      "Food and Agriculture Organization of the United Nations (FAO).")
check("report URL有り（パターン②・本文書式は上と一致）",
      fmt_reference({**gasp, "url": "https://www.fao.org/4/j0243m/j0243m02.pdf"}, "en", D),
      'Gasperini, L., 2003, "Education for rural people: a crucial factor for sustainable development"\n'
      "(https://www.fao.org/4/j0243m/j0243m02.pdf: Retrieved on 5 December 2025)")
check("report URL無し ja（『』にせず「」＋出版社）",
      fmt_reference({"authors": ["田中 太郎"], "year": "2022", "title": "地域開発報告",
                     "publisher": "開発研究所", "source_type": "report"}, "ja", D),
      "田中太郎、2022年、「地域開発報告」、開発研究所.")
check("webpage URL無しは (None:...) を出さない",
      fmt_reference({"year": "2023", "title": "Methods Fact Sheet",
                     "source_type": "webpage"}, "en", D),
      '2023, "Methods Fact Sheet".')

# ── 回帰: 組織/個人の判定（フルネーム誤判定の防止） ──
print("== 回帰: 組織/個人判定 ==")
check("個人3語（カンマ無し）はイニシャル化",
      fmt_reference({"authors": ["Marie Mea Aniasco"], "year": "2024", "title": "ALS Study",
                     "publisher": "DepEd", "source_type": "report"}, "en", D),
      'Aniasco, M. M., 2024, "ALS Study," DepEd.')
check("2著者フルネーム入力でも et al. は付かない",
      fmt_reference({"authors": ["Max Friedrich", "Yuhei Honda"], "year": "2024",
                     "title": "Waste", "journal": "J. Waste", "source_type": "journal"}, "en", D),
      'Friedrich, M. and Y. Honda., 2024, "Waste," *J. Waste*.')
check("出版社が Ltd. 等で終わってもピリオドを重ねない（実データ回帰）",
      fmt_reference({"authors": ["Max Friedrich", "Yuhei Honda", "Silvie Palacios"], "year": "2024",
                     "title": "ORGANIC WASTE SEPARATION FOR LIVESTOCK",
                     "publisher": "Ranas Ltd.", "source_type": "report"}, "en", D),
      'Friedrich, M., Y. Honda. and S. Palacios., 2024, "ORGANIC WASTE SEPARATION FOR LIVESTOCK," Ranas Ltd.')

# ── 回帰: 発行組織が著者を兼ねるとき、出版社として重ねない ──
print("== 回帰: 組織が著者＝出版社のとき重複させない ==")
check("en 組織が著者かつ出版社（RANAS…RANAS. にしない）",
      fmt_reference({"authors": ["RANAS"], "year": "2023", "title": "Fact Sheet",
                     "publisher": "RANAS", "source_type": "report"}, "en", D),
      'RANAS, 2023, "Fact Sheet".')
check("ja 組織が著者かつ出版社",
      fmt_reference({"authors": ["外務省"], "year": "2011", "title": "白書",
                     "publisher": "外務省", "source_type": "report"}, "ja", D),
      "外務省、2011年、「白書」.")
check("出版社が別組織なら従来どおり付く",
      fmt_reference({"authors": ["RANAS"], "year": "2023", "title": "Fact Sheet",
                     "publisher": "Eawag", "source_type": "report"}, "en", D),
      'RANAS, 2023, "Fact Sheet," Eawag.')
check("組織は full 表記（組織語を含む）",
      fmt_intext({"authors": ["Department of Education"], "year": "2024"}, "en"),
      "(Department of Education, 2024)")
check("組織は full 表記（4語以上・School）",
      fmt_intext({"authors": ["Philippine National School for the Blind"], "year": "2020"}, "en"),
      "(Philippine National School for the Blind, 2020)")

# ── 言語判定 ──
print("== 言語判定 ==")
check("analysis優先", detect_lang({"title": "English"}, {"language": "ja"}), "ja")
check("日本語文字で判定", detect_lang({"title": "貧困と教育", "authors": []}), "ja")
check("英語", detect_lang({"title": "Poverty and Education", "authors": ["Smith, J."]}), "en")

print()
if FAILS:
    print(f"❌ {len(FAILS)}件失敗: {FAILS}")
    sys.exit(1)
print("✅ 全テスト合格（2026年版レギュ準拠）")
