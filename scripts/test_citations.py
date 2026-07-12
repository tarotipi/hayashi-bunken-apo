"""citations.py の回帰テスト

【唯一の正】「文献リスト・引用スタイルガイド(暫定版)」2026年5月14日・林光洋
（`参考文献書き方.pdf`）。ガイドに載っている例文を1つ残らずそのまま期待値にしてある。
ここが全部通る＝ガイドの例を100%再現できている、ということ。

実行: .venv/bin/python scripts/test_citations.py
"""

import datetime
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
from citations import (detect_lang, fmt_intext, fmt_intext_narrative,  # noqa: E402
                       fmt_reference, fmt_reference_url)

FAILS = []
# ガイドの取得日の例に合わせる
D_EN = datetime.date(2026, 5, 14)   # Retrieved on 14 May 2026
D_JA = datetime.date(2026, 5, 14)   # 2026年5月14日取得


def check(label, actual, expected):
    if actual == expected:
        print(f"  ✓ {label}")
    else:
        FAILS.append(label)
        print(f"  ✗ {label}\n      期待: {expected!r}\n      実際: {actual!r}")


def ref(m, lang, d=None):
    return fmt_reference(m, lang, accessed=d or (D_JA if lang == "ja" else D_EN))


# ══════════════════════════════════════════════════════════════════
# 2.1 英語論文・本文中の引用（ガイドの例そのもの）
# ══════════════════════════════════════════════════════════════════
print("== 2.1 英語 本文中の引用（カンマ無し） ==")
smith = {"authors": ["Smith, John"], "year": "2020"}
check("(Smith 2020)", fmt_intext(smith, "en"), "(Smith 2020)")
check("(Smith 2020: 15)", fmt_intext(smith, "en", pages="15"), "(Smith 2020: 15)")
check("(Smith 2020: 15-18)", fmt_intext(smith, "en", pages="15-18"), "(Smith 2020: 15-18)")
check("著者2人 (Smith and Jones 2020)",
      fmt_intext({"authors": ["Smith, John", "Alice Jones"], "year": "2020"}, "en"),
      "(Smith and Jones 2020)")
check("著者3人以上 (Smith et al. 2020)",
      fmt_intext({"authors": ["Smith, J.", "A. Jones", "B. Brown"], "year": "2020"}, "en"),
      "(Smith et al. 2020)")
check("文中: Smith (2020)", fmt_intext_narrative(smith, "en"), "Smith (2020)")
check("文中: World Bank (2025)",
      fmt_intext_narrative({"authors": ["World Bank"], "year": "2025"}, "en"),
      "World Bank (2025)")
check("文中: Akita (2023)",
      fmt_intext_narrative({"authors": ["Akita, T."], "year": "2023"}, "en"),
      "Akita (2023)")

# ══════════════════════════════════════════════════════════════════
# 2.2 English References（ガイドの例そのもの）
# ══════════════════════════════════════════════════════════════════
print("== 2.2(1) 単著の本 ==")
check("Hayami 1997",
      ref({"authors": ["Hayami, Yujiro"], "year": "1997",
           "title": "Development Economics: From the Poverty to the Wealth of Nations",
           "place": "New York", "publisher": "Oxford University Press",
           "source_type": "book"}, "en"),
      "Hayami, Y., 1997, *Development Economics: From the Poverty to the Wealth of Nations*, "
      "New York: Oxford University Press.")
check("Sachs 2015",
      ref({"authors": ["Sachs, Jeffrey"], "year": "2015",
           "title": "The Age of Sustainable Development",
           "place": "New York", "publisher": "Columbia University Press",
           "source_type": "book"}, "en"),
      "Sachs, J., 2015, *The Age of Sustainable Development*, New York: Columbia University Press.")

print("== 2.2(2) 共著の本 ==")
check("Banerjee and Duflo 2011",
      ref({"authors": ["Banerjee, Abhijit", "Esther Duflo"], "year": "2011",
           "title": "Poor Economics", "place": "New York", "publisher": "Public Affairs",
           "source_type": "book"}, "en"),
      "Banerjee, A. and E. Duflo, 2011, *Poor Economics*, New York: Public Affairs.")

print("== 2.2(3) 編書論文 ==")
check("Hayami 1998",
      ref({"authors": ["Hayami, Yujiro"], "year": "1998",
           "title": "Toward an Alternative Path of Economic Development",
           "editor": "Hayami, Yujiro",
           "journal": "Toward the Rural-based Development of Commerce and Industry",
           "place": "Washington, D.C.", "publisher": "World Bank",
           "pages": "1-15", "source_type": "chapter"}, "en"),
      'Hayami, Y., 1998, "Toward an Alternative Path of Economic Development," '
      "in Hayami, Y. (ed.), *Toward the Rural-based Development of Commerce and Industry*, "
      "Washington, D.C.: World Bank, pp. 1-15.")

print("== 2.2(4) ジャーナル論文 ==")
check("Bergh and Bjørnskov 2021",
      ref({"authors": ["Bergh, Andreas", "Christian Bjørnskov"], "year": "2021",
           "title": "Trust and Growth",
           "journal": "Journal of Economic Behavior and Organization",
           "volume": "190", "issue": "3", "pages": "24-41",
           "source_type": "journal"}, "en"),
      'Bergh, A. and C. Bjørnskov, 2021, "Trust and Growth," '
      "*Journal of Economic Behavior and Organization*, Vol. 190, No. 3, pp. 24-41.")
check("Dollar and Kraay 2002",
      ref({"authors": ["Dollar, David", "Aart Kraay"], "year": "2002",
           "title": "Growth Is Good for the Poor", "journal": "Journal of Economic Growth",
           "volume": "7", "issue": "3", "pages": "195-225",
           "source_type": "journal"}, "en"),
      'Dollar, D. and A. Kraay, 2002, "Growth Is Good for the Poor," '
      "*Journal of Economic Growth*, Vol. 7, No. 3, pp. 195-225.")

print("== 2.2(5) 調査報告書 ==")
check("ADB 2024",
      ref({"authors": ["ADB"], "year": "2024",
           "title": "Key Indicators for Asia and the Pacific 2024",
           "place": "Manila", "publisher": "Asian Development Bank",
           "source_type": "report"}, "en"),
      "ADB, 2024, *Key Indicators for Asia and the Pacific 2024*, Manila: Asian Development Bank.")
check("UNDP 2024",
      ref({"authors": ["UNDP"], "year": "2024", "title": "Human Development Report 2024",
           "place": "New York", "publisher": "United Nations Development Programme",
           "source_type": "report"}, "en"),
      "UNDP, 2024, *Human Development Report 2024*, "
      "New York: United Nations Development Programme.")

print("== 2.2(6) Working Paper / Discussion Paper ==")
check("Hayashi 1996",
      ref({"authors": ["Hayashi, Mitsuhiro"], "year": "1996",
           "title": "Structural Changes in the Indonesian Industry and Trade",
           "series": "IDCJ Working Paper Series No. 52",
           "place": "Tokyo", "publisher": "International Development Center of Japan",
           "source_type": "working_paper"}, "en"),
      "Hayashi, M., 1996, *Structural Changes in the Indonesian Industry and Trade*, "
      "IDCJ Working Paper Series No. 52, Tokyo: International Development Center of Japan.")

print("== 2.2(7) 学位論文 ==")
check("Aswicahyono 1998",
      ref({"authors": ["Aswicahyono, Haryo"], "year": "1998",
           "title": "Total Factor Productivity in Indonesian Manufacturing, 1975-1993",
           "series": "unpublished PhD Thesis",
           "place": "Canberra", "publisher": "The Australian National University",
           "source_type": "thesis"}, "en"),
      "Aswicahyono, H., 1998, "
      "*Total Factor Productivity in Indonesian Manufacturing, 1975-1993*, "
      "unpublished PhD Thesis, Canberra: The Australian National University.")

print("== 2.2(8) 電子化資料 ==")
check("Webページ JICA 2025",
      ref({"authors": ["JICA"], "year": "2025",
           "title": "Japan Overseas Cooperation Volunteers",
           "url": "https://www.jica.go.jp/", "source_type": "webpage"}, "en"),
      'JICA, 2025, "Japan Overseas Cooperation Volunteers," '
      "(https://www.jica.go.jp/: Retrieved on 14 May 2026).")
check("オンラインDB World Bank 2025",
      ref({"authors": ["World Bank"], "year": "2025", "title": "World Development Indicators",
           "url": "https://databank.worldbank.org/", "source_type": "database"}, "en"),
      "World Bank, 2025, *World Development Indicators*, "
      "(https://databank.worldbank.org/: Retrieved on 14 May 2026).")
check("Webニュース BBC 2025",
      ref({"authors": ["BBC News"], "year": "2025",
           "title": "World Bank Revises Global Growth Forecast",
           "url": "https://www.bbc.com/", "source_type": "news"}, "en"),
      'BBC News, 2025, "World Bank Revises Global Growth Forecast," '
      "(https://www.bbc.com/: Retrieved on 14 May 2026).")

# ══════════════════════════════════════════════════════════════════
# 3.1 日本語論文・本文中の引用（ガイドの例そのもの）
# ══════════════════════════════════════════════════════════════════
print("== 3.1 日本語 本文中の引用（全角カッコ・カンマ無し） ==")
yamada = {"authors": ["山田 太郎"], "year": "2020"}
check("（山田 2020）", fmt_intext(yamada, "ja"), "（山田 2020）")
check("（山田 2020: 15）", fmt_intext(yamada, "ja", pages="15"), "（山田 2020: 15）")
check("（山田 2020: 15-18）", fmt_intext(yamada, "ja", pages="15-18"), "（山田 2020: 15-18）")
check("著者2人（山田・佐藤 2020）",
      fmt_intext({"authors": ["山田 太郎", "佐藤 花子"], "year": "2020"}, "ja"),
      "（山田・佐藤 2020）")
check("著者3人以上（山田他 2020）",
      fmt_intext({"authors": ["山田 太郎", "佐藤 花子", "鈴木 一郎"], "year": "2020"}, "ja"),
      "（山田他 2020）")
check("文中: 速水（1995）",
      fmt_intext_narrative({"authors": ["速水 佑次郎"], "year": "1995"}, "ja"), "速水（1995）")
check("文中: 秋田（2023）",
      fmt_intext_narrative({"authors": ["秋田 隆裕"], "year": "2023"}, "ja"), "秋田（2023）")

# ══════════════════════════════════════════════════════════════════
# 3.2 日本語文献（ガイドの例そのもの。半角カンマ区切り・「年」を付けない）
# ══════════════════════════════════════════════════════════════════
print("== 3.2(1) 単著の本 ==")
check("速水 1995",
      ref({"authors": ["速水 佑次郎"], "year": "1995", "title": "開発経済学",
           "place": "東京", "publisher": "創文社", "source_type": "book"}, "ja"),
      "速水佑次郎, 1995, 『開発経済学』, 東京: 創文社.")
check("大野 2013",
      ref({"authors": ["大野 健一"], "year": "2013", "title": "途上国のグローバリゼーション",
           "place": "東京", "publisher": "有斐閣", "source_type": "book"}, "ja"),
      "大野健一, 2013, 『途上国のグローバリゼーション』, 東京: 有斐閣.")

print("== 3.2(2) 共著の本 ==")
check("大野・桜井 1997",
      ref({"authors": ["大野 健一", "桜井 宏二郎"], "year": "1997",
           "title": "東アジアの経済発展", "place": "東京", "publisher": "日本評論社",
           "source_type": "book"}, "ja"),
      "大野健一・桜井宏二郎, 1997, 『東アジアの経済発展』, 東京: 日本評論社.")

print("== 3.2(4) 編書論文 ==")
check("黒崎 2004",
      ref({"authors": ["黒崎 卓"], "year": "2004", "title": "貧困と所得分配",
           "editor": "絵所 秀紀", "journal": "開発の政治経済学",
           "place": "東京", "publisher": "日本評論社", "pages": "85-110",
           "source_type": "chapter"}, "ja"),
      "黒崎卓, 2004, 「貧困と所得分配」, 絵所秀紀編『開発の政治経済学』, "
      "東京: 日本評論社, pp. 85-110.")

print("== 3.2(5) ジャーナル論文 ==")
check("秋田 2023",
      ref({"authors": ["秋田 隆裕"], "year": "2023", "title": "教育ジニ係数の測定と分解",
           "journal": "アジア経済", "volume": "64", "issue": "2", "pages": "1-25",
           "source_type": "journal"}, "ja"),
      "秋田隆裕, 2023, 「教育ジニ係数の測定と分解」, 『アジア経済』, 第64巻第2号, pp. 1-25.")
check("山形 2021",
      ref({"authors": ["山形 辰史"], "year": "2021", "title": "東南アジアの産業発展",
           "journal": "開発経済学研究", "volume": "15", "issue": "1", "pages": "35-52",
           "source_type": "journal"}, "ja"),
      "山形辰史, 2021, 「東南アジアの産業発展」, 『開発経済学研究』, 第15巻第1号, pp. 35-52.")

print("== 3.2(6) 調査報告書 ==")
check("国際協力機構(JICA) 2024",
      ref({"authors": ["国際協力機構(JICA)"], "year": "2024", "title": "開発協力白書",
           "place": "東京", "publisher": "国際協力機構", "source_type": "report"}, "ja"),
      "国際協力機構(JICA), 2024, 『開発協力白書』, 東京: 国際協力機構.")

print("== 3.2(7) Working Paper ==")
check("林 1996",
      ref({"authors": ["林 光洋"], "year": "1996", "title": "インドネシア工業構造と貿易の変化",
           "series": "IDCJ Working Paper Series No. 52",
           "place": "東京", "publisher": "国際開発センター",
           "source_type": "working_paper"}, "ja"),
      "林光洋, 1996, 『インドネシア工業構造と貿易の変化』, IDCJ Working Paper Series No. 52, "
      "東京: 国際開発センター.")

print("== 3.2(8) 電子化資料 ==")
check("Webページ 外務省 2025",
      ref({"authors": ["外務省"], "year": "2025", "title": "政府開発援助(ODA)",
           "url": "https://www.mofa.go.jp/", "source_type": "webpage"}, "ja"),
      "外務省, 2025, 「政府開発援助(ODA)」, (https://www.mofa.go.jp/: 2026年5月14日取得).")
check("オンラインDB 総務省統計局 2025",
      ref({"authors": ["総務省統計局"], "year": "2025", "title": "e-Stat",
           "url": "https://www.e-stat.go.jp/", "source_type": "database"}, "ja"),
      "総務省統計局, 2025, 「e-Stat」, (https://www.e-stat.go.jp/: 2026年5月14日取得).")
check("Webニュース NHK 2025",
      ref({"authors": ["NHK"], "year": "2025", "title": "世界銀行 世界経済見通しを下方修正",
           "url": "https://www.nhk.or.jp/", "source_type": "news"}, "ja"),
      "NHK, 2025, 「世界銀行 世界経済見通しを下方修正」, (https://www.nhk.or.jp/: 2026年5月14日取得).")

# ══════════════════════════════════════════════════════════════════
# ユーザー確認済みルール・回帰テスト
# ══════════════════════════════════════════════════════════════════
print("== 著者4人以上は3人＋et al.（ユーザー確認済み） ==")
jm = {"year": "2002", "title": "Growth Is Good for the Poor",
      "journal": "Journal of Economic Growth", "volume": "7", "issue": "3",
      "pages": "195-225", "source_type": "journal"}
check("3人は全員",
      ref({**jm, "authors": ["Dollar, David", "Aart Kraay", "John Smith"]}, "en"),
      'Dollar, D., A. Kraay and J. Smith, 2002, "Growth Is Good for the Poor," '
      "*Journal of Economic Growth*, Vol. 7, No. 3, pp. 195-225.")
check("4人は3人＋et al.",
      ref({**jm, "authors": ["Dollar, David", "Aart Kraay", "John Smith", "Ann Brown"]}, "en"),
      'Dollar, D., A. Kraay and J. Smith et al., 2002, "Growth Is Good for the Poor," '
      "*Journal of Economic Growth*, Vol. 7, No. 3, pp. 195-225.")
check("日本語4人以上は3人＋他",
      ref({"authors": ["湯面 百希奈", "是兼 有葵", "高木 絢加", "新屋 奈美"], "year": "2020",
           "title": "栄養の授業実践", "journal": "栄養学雑誌", "volume": "78", "issue": "4",
           "pages": "152-162", "source_type": "journal"}, "ja"),
      "湯面百希奈・是兼有葵・高木絢加他, 2020, 「栄養の授業実践」, 『栄養学雑誌』, "
      "第78巻第4号, pp. 152-162.")

print("== 巻・号は片方しか無ければその情報だけ（ガイド1.2(3)） ==")
check("en 巻のみ",
      ref({"authors": ["Ho, P. M."], "year": "2021", "title": "X", "journal": "Circulation",
           "volume": "119", "source_type": "journal"}, "en"),
      'Ho, P. M., 2021, "X," *Circulation*, Vol. 119.')
check("en 号のみ",
      ref({"authors": ["Ho, P. M."], "year": "2021", "title": "X", "journal": "Circulation",
           "issue": "23", "source_type": "journal"}, "en"),
      'Ho, P. M., 2021, "X," *Circulation*, No. 23.')
check("ja 巻のみ",
      ref({"authors": ["堀 芳枝"], "year": "2021", "title": "X", "journal": "ジェンダー研究",
           "volume": "11", "source_type": "journal"}, "ja"),
      "堀芳枝, 2021, 「X」, 『ジェンダー研究』, 第11巻.")

print("== 書籍・ジャーナル論文にURLを付けない（ガイド1.2(4)） ==")
check("ジャーナル論文はURLを出さない",
      ref({"authors": ["Ho, P. M."], "year": "2021", "title": "X", "journal": "Circulation",
           "volume": "119", "source_type": "journal",
           "url": "https://example.org/x"}, "en"),
      'Ho, P. M., 2021, "X," *Circulation*, Vol. 119.')
check("本はURLを出さない",
      ref({"authors": ["Sachs, J."], "year": "2015", "title": "T", "place": "New York",
           "publisher": "P", "source_type": "book", "url": "https://example.org/x"}, "en"),
      "Sachs, J., 2015, *T*, New York: P.")
check("必要ならURL版に切り替えられる",
      fmt_reference_url({"authors": ["Ho, P. M."], "year": "2021", "title": "X",
                         "journal": "Circulation", "volume": "119",
                         "source_type": "journal", "url": "https://example.org/x"}, "en", D_EN),
      'Ho, P. M., 2021, "X," *Circulation*, Vol. 119, '
      "(https://example.org/x: Retrieved on 14 May 2026).")
check("Webページは標準形式が既にURL付き → URL版なし",
      fmt_reference_url({"authors": ["JICA"], "year": "2025", "title": "X",
                         "source_type": "webpage", "url": "https://x"}, "en", D_EN),
      None)

print("== 個人著者が無ければ発行組織名（Unknown禁止） ==")
check("publisherを著者に",
      ref({"year": "2023", "title": "Fact Sheet", "publisher": "RANAS",
           "place": "Zurich", "source_type": "report"}, "en"),
      "RANAS, 2023, *Fact Sheet*, Zurich: RANAS.")
check("出版地が無ければ出版社だけ",
      ref({"authors": ["RANAS"], "year": "2023", "title": "Fact Sheet",
           "publisher": "RANAS", "source_type": "report"}, "en"),
      "RANAS, 2023, *Fact Sheet*, RANAS.")

print("== 末尾ピリオドを重ねない ==")
check('出版社が "Ltd." で終わる',
      ref({"authors": ["Friedrich, Max"], "year": "2024", "title": "Waste",
           "publisher": "Ranas Ltd.", "source_type": "report"}, "en"),
      "Friedrich, M., 2024, *Waste*, Ranas Ltd.")

print("== 回帰: 組織を人名に誤変換しない（実データで発生したバグ） ==")
check('"The Manila Times" を "Times, T. M." にしない',
      ref({"authors": ["The Manila Times"], "year": "2025", "title": "X",
           "url": "https://www.manilatimes.net/x", "source_type": "news"}, "en"),
      'The Manila Times, 2025, "X," (https://www.manilatimes.net/x: Retrieved on 14 May 2026).')
check("BBC News はそのまま",
      fmt_intext({"authors": ["BBC News"], "year": "2025"}, "en"), "(BBC News 2025)")
check("Ranas Ltd. はそのまま",
      fmt_intext({"authors": ["Ranas Ltd."], "year": "2024"}, "en"), "(Ranas Ltd. 2024)")
check("個人3語はイニシャル化する（誤って組織にしない）",
      ref({"authors": ["Marie Mea Aniasco"], "year": "2024", "title": "ALS Study",
           "publisher": "DepEd", "place": "Manila", "source_type": "report"}, "en"),
      "Aniasco, M. M., 2024, *ALS Study*, Manila: DepEd.")
check("Department of Education は組織",
      fmt_intext({"authors": ["Department of Education"], "year": "2024"}, "en"),
      "(Department of Education 2024)")

print("== 言語判定 ==")
check("analysis優先", detect_lang({"title": "English"}, {"language": "ja"}), "ja")
check("日本語文字で判定", detect_lang({"title": "貧困と教育", "authors": []}), "ja")
check("英語", detect_lang({"title": "Poverty and Education", "authors": ["Smith, J."]}), "en")

print()
if FAILS:
    print(f"❌ {len(FAILS)}件失敗: {FAILS}")
    sys.exit(1)
print("✅ 全テスト合格（2026年5月14日ガイドの例文を100%再現）")
