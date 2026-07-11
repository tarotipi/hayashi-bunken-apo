/* static/reflist.js（参考文献一括コピーの組み立て）の単体テスト。
   実行: node scripts/test_reflist.js */
'use strict';
const path = require('path');
const { build, addYearSuffixes } = require(path.join(__dirname, '..', 'static', 'reflist.js'));

let fails = 0;
function check(label, actual, expected) {
  const a = JSON.stringify(actual), e = JSON.stringify(expected);
  if (a === e) console.log(`  ✓ ${label}`);
  else { fails++; console.log(`  ✗ ${label}\n      期待: ${e}\n      実際: ${a}`); }
}

console.log('== 並び順（日本語→英語・グループ内は表記文字列順） ==');
{
  const items = [
    { reference: 'Gamma, A. E., J. Slekiene and G. von Medeazza *et al.*, 2017, "Ebola," *BMC*.', ja: false },
    // meta.authors[0] が "Max Friedrich"（名→姓）でも表記は Friedrich, M. → F の位置に並ぶこと
    { reference: 'Friedrich, M., Y. Honda. and S. Palacios., 2024, "Waste," Ranas Ltd.', ja: false },
    { reference: '堀芳枝、2021年、「フィリピンにおける経済のグローバル化」、『ジェンダー研究21』、第11巻、pp.9-34.', ja: true },
    { reference: 'Abad, G. R. and P. G. Galleto., 2020, "ALS," *CJES*.', ja: false },
  ];
  const r = build(items, 'all');
  check('件数', r.count, 4);
  const lines = r.text.split('\n');
  check('先頭に＜日本語文献＞見出し', lines[0], '＜日本語文献＞');
  check('日本語文献が英語より先', lines[1].startsWith('堀芳枝'), true);
  const enOrder = r.text.indexOf('Abad') < r.text.indexOf('Friedrich')
    && r.text.indexOf('Friedrich') < r.text.indexOf('Gamma');
  check('英語はABC順（Abad→Friedrich→Gamma）', enOrder, true);
  check('＜英語文献＞見出しあり', r.text.includes('＜英語文献＞'), true);
}

console.log('== 見出しは両方あるときだけ ==');
{
  const en = [{ reference: 'Ho, P. M., 2021, "X," *Circ*.', ja: false }];
  check('英語のみなら見出しなし', build(en, 'all').text.includes('＜'), false);
  check('enフィルター', build(en, 'en').count, 1);
  check('jaフィルターで0件', build(en, 'ja').count, 0);
}

console.log('== 同一著者・同一年の a/b 添字（2026年版レギュ） ==');
{
  const ja = [
    '国連UNHCR協会、2016年、「難民の子ども達の教育危機」\n（https://a：2025年11月13日取得）',
    '国連UNHCR協会、2016年、「教育支援」\n（https://b：2025年10月25日取得）',
    '外務省、2016年、「別著者は添字なし」',
  ];
  const out = addYearSuffixes(ja, 'ja');
  check('1件目 2016a年', out[0].includes('2016a年'), true);
  check('2件目 2016b年', out[1].includes('2016b年'), true);
  check('別著者は添字なし', out[2].includes('2016年'), true);
  check('URL行は変更しない', out[0].split('\n')[1], '（https://a：2025年11月13日取得）');
}
{
  const en = [
    'Ho, P. M., 2021, "First," *Circ*, Volume 1, pp.1-2.',
    'Ho, P. M., 2021, "Second," *Circ*, Volume 2, pp.3-4.',
    'Ho, P. M., 2020, "Other year," *Circ*.',
  ];
  const out = addYearSuffixes(en, 'en');
  check('en 2021a', out[0].includes(', 2021a,'), true);
  check('en 2021b', out[1].includes(', 2021b,'), true);
  check('en 年違いは添字なし', out[2].includes(', 2020,'), true);
}

console.log('== 年なし・空文献はそのまま／除外 ==');
{
  const out = addYearSuffixes(['日下渉、年不詳、「第４章」.', '日下渉、年不詳、「第５章」.'], 'ja');
  check('年不詳は添字なし', out[0].includes('年不詳'), true);
  check('空referenceは数えない', build([{ reference: '', ja: true }], 'all').count, 0);
}

console.log();
if (fails) { console.log(`❌ ${fails}件失敗`); process.exit(1); }
console.log('✅ reflist 全テスト合格');
