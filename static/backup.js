'use strict';
/* データのバックアップ / 復元（両ページ共通の自己完結モジュール）。
   サイドバーの #btn-backup（書き出し）・#btn-restore（読み込み）を担当。
   対象: 論文（分析・引用・メモ含む）・共有リンク・班設定。
   対象外: PDF/画像バイナリ・アポ管理データ。
   fetchはaccess.jsが合言葉ヘッダを自動付与するのでゲート下でも動く。 */

(function () {
  function toast(msg) {
    const t = document.getElementById('toast');
    if (!t) return;
    t.textContent = msg; t.classList.add('show');
    clearTimeout(toast._t); toast._t = setTimeout(() => t.classList.remove('show'), 3000);
  }

  async function doExport() {
    try {
      const res = await fetch('/api/export');
      if (!res.ok) { toast('❌ 書き出しに失敗しました'); return; }
      const data = await res.json();
      const blob = new Blob([JSON.stringify(data, null, 2)], { type: 'application/json' });
      const url = URL.createObjectURL(blob);
      const d = new Date();
      const stamp = `${d.getFullYear()}${String(d.getMonth() + 1).padStart(2, '0')}${String(d.getDate()).padStart(2, '0')}`;
      const a = document.createElement('a');
      a.href = url;
      a.download = `hayashi-bunken-backup-${stamp}.json`;
      document.body.appendChild(a); a.click(); a.remove();
      URL.revokeObjectURL(url);
      const n = (data.papers || []).length;
      toast(`⬇️ ${n}件をバックアップしました（ダウンロード済み）`);
    } catch (e) { toast(`❌ ${e.message}`); }
  }

  const picker = document.createElement('input');
  picker.type = 'file';
  picker.accept = 'application/json,.json';
  picker.hidden = true;
  document.body.appendChild(picker);

  picker.addEventListener('change', async () => {
    const file = picker.files[0];
    picker.value = '';
    if (!file) return;
    if (!confirm('バックアップファイルを読み込みます。\n同じ論文（同一ID）は重複せずスキップされます。よろしいですか？')) return;
    let data;
    try { data = JSON.parse(await file.text()); }
    catch { toast('❌ ファイルを読み込めませんでした（JSON形式ではありません）'); return; }
    try {
      const res = await fetch('/api/import', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(data),
      });
      const d = await res.json();
      if (!res.ok) { toast(`❌ ${d.error || '復元に失敗しました'}`); return; }
      toast(`⬆️ 復元完了：論文${d.added}件追加（${d.skipped}件は既存でスキップ）`);
      setTimeout(() => location.reload(), 1500);
    } catch (e) { toast(`❌ ${e.message}`); }
  });

  document.getElementById('btn-backup')?.addEventListener('click', doExport);
  document.getElementById('btn-restore')?.addEventListener('click', () => picker.click());
})();
