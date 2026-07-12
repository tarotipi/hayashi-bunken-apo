/* static/reflist.js（参考文献一括コピーの組み立て）の単体テスト。
   期待値は「文献リスト・引用スタイルガイド(暫定版)」2026年5月14日・林光洋 の
   3.2(4)「文献リストの例」および 1.2(2)「文献配列」。
   実行: node scripts/test_reflist.js */
'use strict';
const path = require('path');
const { build, addYearSuffixes, toHiragana } = require(path.join(__dirname, '..', 'static', 'reflist.js'));

let fails = 0;
function check(label, actual, expected) {
  const a = JSON.stringify(actual), e = JSON.stringify(expected);
  if (a === e) console.log(`  ✓ ${label}`);
  else { fails++; console.log(`  ✗ ${label}\n      期待: ${e}\n      実際: ${a}`); }
}

console.log('== ガイド3.2(4)「文献リストの例」を再現する ==');
{
  // ガイドの例（日本語文献: 秋田→大野→速水→JICA、英語文献: ADB→Banerjee→Dollar）
  const items = [
    { reference: 'Dollar, D. and A. Kraay, 2002, "Growth Is Good for the Poor," *Journal of Economic Growth*, Vol. 7, No. 3, pp. 195-225.', ja: false },
    { reference: 'JICA, 2024, 『開発協力白書』, 東京: 国際協力機構.', ja: true, reading: '' },
    { reference: '速水佑次郎, 1995, 『開発経済学』, 東京: 創文社.', ja: true, reading: 'はやみ' },
    { reference: 'ADB, 2024, *Key Indicators for Asia and the Pacific 2024*, Manila: Asian Development Bank.', ja: false },
    { reference: '秋田隆裕, 2023, 「教育ジニ係数の測定と分解」, 『アジア経済』, 第64巻第2号, pp. 1-25.', ja: true, reading: 'あきた' },
    { reference: 'Banerjee, A. and E. Duflo, 2011, *Poor Economics*, New York: Public Affairs.', ja: false },
    { reference: '大野健一, 2013, 『途上国のグローバリゼーション』, 東京: 有斐閣.', ja: true, reading: 'おおの' },
  ];
  const r = build(items, 'all');
  check('件数', r.count, 7);
  check('ガイドの例と完全一致', r.text, [
    '【日本語文献】',
    '秋田隆裕, 2023, 「教育ジニ係数の測定と分解」, 『アジア経済』, 第64巻第2号, pp. 1-25.',
    '大野健一, 2013, 『途上国のグローバリゼーション』, 東京: 有斐閣.',
    '速水佑次郎, 1995, 『開発経済学』, 東京: 創文社.',
    'JICA, 2024, 『開発協力白書』, 東京: 国際協力機構.',
    '',
    '【英語文献】',
    'ADB, 2024, *Key Indicators for Asia and the Pacific 2024*, Manila: Asian Development Bank.',
    'Banerjee, A. and E. Duflo, 2011, *Poor Economics*, New York: Public Affairs.',
    'Dollar, D. and A. Kraay, 2002, "Growth Is Good for the Poor," *Journal of Economic Growth*, Vol. 7, No. 3, pp. 195-225.',
  ].join('\n'));
  check('文献ごとに改行（空行を挟まない）', r.text.includes('pp. 1-25.\n大野健一'), true);
  check('日本語著者→アルファベット組織（JICAは最後）',
    r.text.indexOf('速水') < r.text.indexOf('JICA'), true);
}

console.log('== 1.2(2) 同一著者は新しい文献を先に置く ==');
{
  const items = [
    { reference: 'Smith, J., 2015, *Old Book*, London: A.', ja: false },
    { reference: 'Smith, J., 2022, *New Book*, London: A.', ja: false },
    { reference: 'Adams, B., 2020, *Other*, London: A.', ja: false },
  ];
  const lines = build(items, 'en').text.split('\n');
  check('著者順（Adams→Smith）', lines[0].startsWith('Adams'), true);
  check('同一著者は新しい年が先（2022→2015）',
    [lines[1].includes('2022'), lines[2].includes('2015')], [true, true]);
}
{
  const items = [
    { reference: '速水佑次郎, 1995, 『開発経済学』, 東京: 創文社.', ja: true, reading: 'はやみ' },
    { reference: '速水佑次郎, 2000, 『新しい本』, 東京: 創文社.', ja: true, reading: 'はやみ' },
  ];
  const lines = build(items, 'ja').text.split('\n');
  check('日本語も同一著者は新しい年が先', lines[0].includes('2000'), true);
}

console.log('== 1.2(2) 同一著者・同一年は 2024a, 2024b ==');
{
  const items = [
    { reference: 'JICA, 2016, 「難民の子ども達の教育危機」, (https://a: 2025年11月13日取得).', ja: true },
    { reference: 'JICA, 2016, 「教育支援」, (https://b: 2025年10月25日取得).', ja: true },
    { reference: '外務省, 2016, 「別著者は添字なし」, (https://c: 2025年1月1日取得).', ja: true, reading: 'がいむしょう' },
  ];
  const r = build(items, 'ja');
  check('2016a が付く', r.text.includes('JICA, 2016a,'), true);
  check('2016b が付く', r.text.includes('JICA, 2016b,'), true);
  check('別著者には添字が付かない', r.text.includes('外務省, 2016,'), true);
}
{
  const en = addYearSuffixes([
    'Ho, P. M., 2021, "First," *Circ*, Vol. 1.',
    'Ho, P. M., 2021, "Second," *Circ*, Vol. 2.',
    'Ho, P. M., 2020, "Other year," *Circ*.',
  ]);
  check('en 2021a', en[0].includes(', 2021a,'), true);
  check('en 2021b', en[1].includes(', 2021b,'), true);
  check('en 年違いは添字なし', en[2].includes(', 2020,'), true);
}

console.log('== 見出しは日本語・英語の両方があるときだけ ==');
{
  const en = [{ reference: 'Ho, P. M., 2021, "X," *Circ*.', ja: false }];
  check('英語のみなら見出しなし', build(en, 'all').text.includes('【'), false);
  check('enフィルター', build(en, 'en').count, 1);
  check('jaフィルターで0件', build(en, 'ja').count, 0);
}

console.log('== 読み（author_kana）まわり ==');
{
  check('カタカナの読みもひらがな扱い', toHiragana('ハヤミ'), 'はやみ');
  const items = [
    { reference: '速水佑次郎, 1995, 『開発経済学』, 東京: 創文社.', ja: true, reading: '' },
    { reference: 'JICA, 2024, 『開発協力白書』, 東京: 国際協力機構.', ja: true, reading: '' },
  ];
  const r = build(items, 'ja');
  check('読み未設定の日本語著者だけ数える（組織JICAは対象外）', r.missingReading, 1);
  check('読み未設定でも落ちずに出力する', r.count, 2);
  check('英語のみのときmissingReadingは0',
    build([{ reference: 'Ho, P. M., 2021, "X," *Circ*.', ja: false }], 'en').missingReading, 0);
}
{
  check('空referenceは数えない', build([{ reference: '', ja: true }], 'all').count, 0);
}

console.log();
if (fails) { console.log(`❌ ${fails}件失敗`); process.exit(1); }
console.log('✅ reflist 全テスト合格（2026年5月14日ガイド準拠）');
