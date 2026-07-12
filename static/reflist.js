/* 参考文献リストの組み立て（純粋ロジック・DOM非依存）
   main.js の一括コピーから使う。node でも読めるため単体テスト可能:
   node scripts/test_reflist.js

   【唯一の正】「文献リスト・引用スタイルガイド(暫定版)」2026年5月14日・林光洋
   （参考文献書き方.pdf）。ここが規定する並び順:
   - 3.2(1) 日本語文献を先に、英語文献を後に置く
   - 3.2(1) 日本語文献内では「日本語著者 → アルファベット表記の組織著者」の順
     （例: 秋田, 大野, 速水, JICA）。日本語著者は author_kana の読みであいうえお順
   - 3.2(1) 英語文献内はアルファベット順
   - 1.2(2) 同一著者は「新しい文献を先に置く」（発行年の降順）
   - 1.2(2) 同一著者・同一年は 2024a, 2024b で区別する
   - 1文献＝1行（コピー時は文献ごとに改行。Word側で段落になる） */
(function (root) {
  'use strict';

  // 参考文献文字列は「著者, 年, …」で始まる（citations.py が保証）
  const HEAD_RE = /^(.*?),\s(\d{4}),/;
  const JA_CHAR_RE = /[぀-ヿ㐀-䶿一-鿿]/;

  const parse = (ref) => {
    const m = (ref || '').match(HEAD_RE);
    return m ? { author: m[1].trim(), year: parseInt(m[2], 10) }
             : { author: (ref || '').trim(), year: 0 };
  };

  // カタカナ→ひらがな（読みの表記ゆれを吸収してから比較する）
  const toHiragana = s => (s || '').replace(/[ァ-ヶ]/g,
    c => String.fromCharCode(c.charCodeAt(0) - 0x60));

  /* 同一著者・同一年の文献に a/b/c… を振る（refsはソート済み前提）。
     年は「, 2024,」の形（日本語文献も同じ書式） */
  function addYearSuffixes(refs) {
    const groups = new Map();  // "著者|年" → [index, ...]
    refs.forEach((r, i) => {
      const m = r.match(HEAD_RE);
      if (!m) return;
      const key = `${m[1].trim()}|${m[2]}`;
      if (!groups.has(key)) groups.set(key, []);
      groups.get(key).push(i);
    });
    const out = refs.slice();
    for (const idxs of groups.values()) {
      if (idxs.length < 2 || idxs.length > 26) continue;
      idxs.forEach((refIdx, k) => {
        const letter = String.fromCharCode(97 + k);  // a, b, c...
        out[refIdx] = out[refIdx].replace(HEAD_RE, `$1, $2${letter},`);
      });
    }
    return out;
  }

  /* 日本語文献: 日本語著者（あいうえお順）→ アルファベット表記の組織著者（ABC順）
     同一著者は新しい文献を先に置く */
  function cmpJa(a, b) {
    const ja = JA_CHAR_RE.test(a.author) ? 0 : 1;
    const jb = JA_CHAR_RE.test(b.author) ? 0 : 1;
    if (ja !== jb) return ja - jb;
    const ka = ja === 0 ? (toHiragana((a.reading || '').trim()) || a.author) : a.author.toLowerCase();
    const kb = jb === 0 ? (toHiragana((b.reading || '').trim()) || b.author) : b.author.toLowerCase();
    const c = ka.localeCompare(kb, 'ja');
    if (c) return c;
    if (a.year !== b.year) return b.year - a.year;   // 同一著者は新しい順
    return a.reference.localeCompare(b.reference, 'ja');
  }

  /* 英語文献: 著者のアルファベット順。同一著者は新しい文献を先に置く */
  function cmpEn(a, b) {
    const c = a.author.toLowerCase().localeCompare(b.author.toLowerCase(), 'en');
    if (c) return c;
    if (a.year !== b.year) return b.year - a.year;
    return a.reference.localeCompare(b.reference, 'en');
  }

  /* items: [{ reference, ja, reading }]
       reading = meta.author_kana（日本語文献のあいうえお順に使う）
     langFilter: 'all' | 'ja' | 'en'
     → { text, count, missingReading } missingReading=読み未設定の日本語文献の件数 */
  function build(items, langFilter = 'all') {
    const valid = (items || [])
      .filter(x => (x.reference || '').trim())
      .map(x => ({ ...x, reference: x.reference.trim(), ...parse(x.reference) }));

    const ja = valid.filter(x => x.ja).sort(cmpJa);
    const en = valid.filter(x => !x.ja).sort(cmpEn);
    const jaRefs = addYearSuffixes(ja.map(x => x.reference));
    const enRefs = addYearSuffixes(en.map(x => x.reference));
    // 読みが無いのは「日本語著者の」日本語文献だけ問題になる（JICA等の組織はABC順で並ぶ）
    const missingReading = ja.filter(
      x => JA_CHAR_RE.test(x.author) && !(x.reading || '').trim()).length;

    const out = (text, count) => ({ text, count, missingReading });
    if (langFilter === 'ja') return out(jaRefs.join('\n'), jaRefs.length);
    if (langFilter === 'en') return { text: enRefs.join('\n'), count: enRefs.length, missingReading: 0 };

    const both = jaRefs.length > 0 && enRefs.length > 0;
    const sections = [];
    if (jaRefs.length) sections.push((both ? '【日本語文献】\n' : '') + jaRefs.join('\n'));
    if (enRefs.length) sections.push((both ? '【英語文献】\n' : '') + enRefs.join('\n'));
    return out(sections.join('\n\n'), jaRefs.length + enRefs.length);
  }

  root.RefList = { build, addYearSuffixes, toHiragana };
  if (typeof module !== 'undefined' && module.exports) module.exports = root.RefList;
})(typeof globalThis !== 'undefined' ? globalThis : this);
