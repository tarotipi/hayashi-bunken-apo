/* 参考文献リストの組み立て（純粋ロジック・DOM非依存）
   main.js の一括コピーから使う。node でも読めるため単体テスト可能:
   node scripts/test_reflist.js

   ルール（2026年版レギュ＋2025年度先輩論文の実例準拠）:
   - 日本語文献 → 英語文献 の順。両方あるときは ＜日本語文献＞/＜英語文献＞ の見出しを付ける
   - 各グループ内は参考文献の文字列そのもの（＝著者表記）で整列。
     meta.authors[0] ではなく整形済み文字列で並べるのは、Geminiが
     "Max Friedrich" のように名→姓順で返しても表記は "Friedrich, M." になるため
   - 同一著者・同一発行年は年に a/b/c… を添える（例: 2016a年 / 2016a,）
   - 同一文献内の改行（パターン②のURL行）はそのまま保持 */
(function (root) {
  'use strict';

  // 年表記: ja「著者、2016年、" / en "Authors, 2016,"（各文献の最初の1回だけ差し替える）
  const YEAR_RE = { ja: /、(\d{4})年、/, en: /, (\d{4}),/ };

  /* 「年より前の部分（＝著者名）＋年」が同じ文献に a/b/c… を振る。
     refs はソート済み前提（並び順どおりに a, b, … が付く） */
  function addYearSuffixes(refs, lang) {
    const re = YEAR_RE[lang];
    const groups = new Map(); // "著者部|年" → [index, ...]
    refs.forEach((r, i) => {
      const m = r.match(re);
      if (!m) return;
      const key = `${r.slice(0, m.index).trim()}|${m[1]}`;
      if (!groups.has(key)) groups.set(key, []);
      groups.get(key).push(i);
    });
    const out = refs.slice();
    for (const idxs of groups.values()) {
      if (idxs.length < 2 || idxs.length > 26) continue; // 26件超の同名同年は想定外
      idxs.forEach((refIdx, k) => {
        const letter = String.fromCharCode(97 + k); // a, b, c...
        out[refIdx] = out[refIdx].replace(
          re, lang === 'ja' ? `、$1${letter}年、` : `, $1${letter},`);
      });
    }
    return out;
  }

  /* items: [{ reference: string, ja: boolean }]
     langFilter: 'all' | 'ja' | 'en'
     → { text, count } */
  function build(items, langFilter = 'all') {
    const valid = items.filter(x => (x.reference || '').trim());
    const key = x => x.reference.trim().toLowerCase();
    const ja = valid.filter(x => x.ja)
      .sort((a, b) => key(a).localeCompare(key(b), 'ja'));
    const en = valid.filter(x => !x.ja)
      .sort((a, b) => key(a).localeCompare(key(b), 'en'));
    const jaRefs = addYearSuffixes(ja.map(x => x.reference), 'ja');
    const enRefs = addYearSuffixes(en.map(x => x.reference), 'en');

    if (langFilter === 'ja') return { text: jaRefs.join('\n\n'), count: jaRefs.length };
    if (langFilter === 'en') return { text: enRefs.join('\n\n'), count: enRefs.length };

    const both = jaRefs.length > 0 && enRefs.length > 0;
    const sections = [];
    if (jaRefs.length) sections.push((both ? '＜日本語文献＞\n' : '') + jaRefs.join('\n\n'));
    if (enRefs.length) sections.push((both ? '＜英語文献＞\n' : '') + enRefs.join('\n\n'));
    return { text: sections.join('\n\n'), count: jaRefs.length + enRefs.length };
  }

  root.RefList = { build, addYearSuffixes };
  if (typeof module !== 'undefined' && module.exports) module.exports = root.RefList;
})(typeof globalThis !== 'undefined' ? globalThis : this);
