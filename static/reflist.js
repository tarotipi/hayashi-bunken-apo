/* 参考文献リストの組み立て（純粋ロジック・DOM非依存）
   main.js の一括コピーから使う。node でも読めるため単体テスト可能:
   node scripts/test_reflist.js

   ルール（2026年版レギュ＋2025年度先輩論文の実例準拠）:
   - 日本語文献 → 英語文献 の順。両方あるときは ＜日本語文献＞/＜英語文献＞ の見出しを付ける
   - 日本語は「あいうえお順」＝ meta.author_kana（第1著者の読み）で整列。
     漢字では読み順にできないため（例: JICA→「ジャイカ」の位置に並ぶ）。
     読みが無い文献は参考文献文字列で並ぶので、コピー時に未設定件数を警告する
   - 英語はアルファベット順。参考文献の文字列そのもの（＝著者表記）で整列する。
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

  // カタカナ→ひらがな（読みの表記ゆれを吸収してから比較する）
  const toHiragana = s => (s || '').replace(/[ァ-ヶ]/g,
    c => String.fromCharCode(c.charCodeAt(0) - 0x60));

  /* 日本語のソートキー: 読み（あいうえお順）。読みが無ければ参考文献文字列で代用。
     読みが同じときは参考文献文字列で決着（同姓の別著者・同著者の複数文献） */
  const jaKey = x => [toHiragana((x.reading || '').trim()) || x.reference.trim(),
                      x.reference.trim()];
  const cmpJa = (a, b) => {
    const [ka, ra] = jaKey(a), [kb, rb] = jaKey(b);
    return ka.localeCompare(kb, 'ja') || ra.localeCompare(rb, 'ja');
  };
  const cmpEn = (a, b) =>
    a.reference.trim().toLowerCase().localeCompare(b.reference.trim().toLowerCase(), 'en');

  /* items: [{ reference: string, ja: boolean, reading?: string }]
       reading = meta.author_kana（第1著者の読み。日本語文献のあいうえお順に使う）
     langFilter: 'all' | 'ja' | 'en'
     → { text, count, missingReading } missingReading=読み未設定の日本語文献の件数 */
  function build(items, langFilter = 'all') {
    const valid = items.filter(x => (x.reference || '').trim());
    const ja = valid.filter(x => x.ja).sort(cmpJa);
    const en = valid.filter(x => !x.ja).sort(cmpEn);
    const jaRefs = addYearSuffixes(ja.map(x => x.reference), 'ja');
    const enRefs = addYearSuffixes(en.map(x => x.reference), 'en');
    const missingReading = ja.filter(x => !(x.reading || '').trim()).length;

    const out = (text, count) => ({ text, count, missingReading });
    if (langFilter === 'ja') return out(jaRefs.join('\n\n'), jaRefs.length);
    if (langFilter === 'en') return { text: enRefs.join('\n\n'), count: enRefs.length, missingReading: 0 };

    const both = jaRefs.length > 0 && enRefs.length > 0;
    const sections = [];
    if (jaRefs.length) sections.push((both ? '＜日本語文献＞\n' : '') + jaRefs.join('\n\n'));
    if (enRefs.length) sections.push((both ? '＜英語文献＞\n' : '') + enRefs.join('\n\n'));
    return out(sections.join('\n\n'), jaRefs.length + enRefs.length);
  }

  root.RefList = { build, addYearSuffixes, toHiragana };
  if (typeof module !== 'undefined' && module.exports) module.exports = root.RefList;
})(typeof globalThis !== 'undefined' ? globalThis : this);
