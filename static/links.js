'use strict';
/* 班の共有リンク（Googleドキュメント/スプレッドシート等の置き場）
   文献管理・アポ管理の両ページから使う自己完結モジュール。
   ヘッダーの #btn-links を押すとモーダルを開く。 */

(function () {
  let links = [];
  let editId = null;
  let hanView = 'all';  // すべて | ''(全体共通) | A-D

  const esc = s => String(s ?? '').replace(/[&<>"']/g,
    c => ({ '&':'&amp;', '<':'&lt;', '>':'&gt;', '"':'&quot;', "'":'&#39;' }[c]));
  /* href属性用: javascript:/data:等の実行可能スキームを弾く（許可: http/https/mailto） */
  const safeHref = url => {
    const u = String(url ?? '').trim();
    if (/^(https?:|mailto:)/i.test(u)) return esc(u);
    if (/^\/\//.test(u)) return esc('https:' + u);
    if (u && !/^[a-z][a-z0-9+.-]*:/i.test(u)) return esc(u);
    return '#';
  };

  function toast(msg) {
    const t = document.getElementById('toast');
    if (!t) return;
    t.textContent = msg;
    t.classList.add('show');
    clearTimeout(toast._t);
    toast._t = setTimeout(() => t.classList.remove('show'), 2500);
  }

  function linkIcon(url) {
    if (/docs\.google\.com\/document/.test(url)) return '📄';
    if (/docs\.google\.com\/spreadsheets/.test(url)) return '📊';
    if (/docs\.google\.com\/presentation/.test(url)) return '📽';
    if (/docs\.google\.com\/forms/.test(url)) return '📝';
    if (/drive\.google\.com/.test(url)) return '📁';
    return '🔗';
  }

  // ── モーダルDOM（初回に生成） ──
  const overlay = document.createElement('div');
  overlay.className = 'modal-overlay';
  overlay.id = 'links-modal';
  overlay.hidden = true;
  overlay.innerHTML = `
    <div class="modal">
      <h2>🔗 班の共有リンク</h2>
      <p class="modal-hint" style="margin-top:-8px">研究計画書・調査票などの共有ドキュメント置き場。リンクとラベルはいつでも変更できます。</p>
      <div class="filters" id="links-han-filter" style="margin-bottom:10px">
        <button class="filter-btn active" data-lkhan="all">すべて</button>
        <button class="filter-btn" data-lkhan="">全体共通</button>
        ${['A', 'B', 'C', 'D'].map(h => `<button class="filter-btn" data-lkhan="${h}">${h}班</button>`).join('')}
      </div>
      <div id="links-list"></div>
      <div class="links-add">
        <select id="lk-han">
          <option value="">全体</option>
          ${['A', 'B', 'C', 'D'].map(h => `<option value="${h}">${h}班</option>`).join('')}
        </select>
        <input id="lk-label" placeholder="何のリンクか（例: 研究計画書）">
        <input id="lk-url" placeholder="https://docs.google.com/...">
        <button class="btn-primary" id="lk-add">追加</button>
      </div>
      <div class="modal-actions" style="margin-top:12px">
        <button class="btn-plain" id="lk-close">閉じる</button>
      </div>
    </div>`;
  document.body.appendChild(overlay);
  const listEl = overlay.querySelector('#links-list');

  function rowHTML(l) {
    if (editId === l.id) {
      return `
<div class="link-row editing" data-id="${l.id}">
  <select class="lk-e-han">
    <option value="" ${!l.han ? 'selected' : ''}>全体</option>
    ${['A', 'B', 'C', 'D'].map(h => `<option value="${h}" ${l.han === h ? 'selected' : ''}>${h}班</option>`).join('')}
  </select>
  <div class="link-edit-fields">
    <input class="lk-e-label" value="${esc(l.label)}" placeholder="何のリンクか">
    <input class="lk-e-url" value="${esc(l.url)}" placeholder="URL">
  </div>
  <button class="btn-icon" data-lk="save" data-id="${l.id}">保存</button>
  <button class="btn-icon" data-lk="cancel">キャンセル</button>
</div>`;
    }
    return `
<div class="link-row" data-id="${l.id}">
  <span class="han-badge han-${esc(l.han)}">${esc(l.han || '全')}</span>
  <a class="link-label" href="${safeHref(l.url)}" target="_blank" rel="noopener"
     title="${esc(l.url)}">${linkIcon(l.url)} ${esc(l.label || '(名称未設定)')}</a>
  <button class="btn-mini" data-lk="edit" data-id="${l.id}" title="ラベル・URLを変更">✏️</button>
  <button class="btn-mini" data-lk="del" data-id="${l.id}" title="削除">✕</button>
</div>`;
  }

  function visibleLinks() {
    if (hanView === 'all') return links;
    if (hanView === '') return links.filter(l => !l.han);
    // 班選択時はその班＋全体共通を表示
    return links.filter(l => l.han === hanView || !l.han);
  }

  function render() {
    const list = visibleLinks();
    listEl.innerHTML = list.length
      ? list.map(rowHTML).join('')
      : '<div class="notice" style="margin-bottom:10px">この表示条件のリンクはまだありません。下から追加してください。</div>';
    overlay.querySelectorAll('[data-lkhan]').forEach(b =>
      b.classList.toggle('active', b.dataset.lkhan === hanView ||
        (hanView === 'all' && b.dataset.lkhan === 'all')));
  }

  async function api(method, path, body) {
    const res = await fetch(path, {
      method,
      headers: body ? { 'Content-Type': 'application/json' } : undefined,
      body: body ? JSON.stringify(body) : undefined,
    });
    if (!res.ok) { toast('❌ 保存に失敗しました'); throw new Error(String(res.status)); }
    return res.json();
  }

  async function open() {
    overlay.hidden = false;
    links = await api('GET', '/api/links');
    render();
  }
  function close() { overlay.hidden = true; editId = null; }

  overlay.addEventListener('click', async e => {
    if (e.target === overlay || e.target.id === 'lk-close') { close(); return; }

    const hanBtn = e.target.closest('[data-lkhan]');
    if (hanBtn) {
      hanView = hanBtn.dataset.lkhan;
      // 班を選んでいる時は追加フォームの班も合わせる（全体共通/すべて→全体）
      overlay.querySelector('#lk-han').value = (hanView === 'all' || hanView === '') ? '' : hanView;
      render();
      return;
    }

    if (e.target.id === 'lk-add') {
      const label = overlay.querySelector('#lk-label').value.trim();
      const url = overlay.querySelector('#lk-url').value.trim();
      if (!label || !url) { toast('ラベルとURLを入力してください'); return; }
      links = await api('POST', '/api/links', {
        han: overlay.querySelector('#lk-han').value, label, url,
      });
      overlay.querySelector('#lk-label').value = '';
      overlay.querySelector('#lk-url').value = '';
      render();
      toast('✅ リンクを追加しました');
      return;
    }

    const btn = e.target.closest('[data-lk]');
    if (!btn) return;
    const id = btn.dataset.id;
    if (btn.dataset.lk === 'edit') { editId = id; render(); return; }
    if (btn.dataset.lk === 'cancel') { editId = null; render(); return; }
    if (btn.dataset.lk === 'save') {
      const row = btn.closest('.link-row');
      links = await api('PATCH', `/api/links/${id}`, {
        han: row.querySelector('.lk-e-han').value,
        label: row.querySelector('.lk-e-label').value.trim(),
        url: row.querySelector('.lk-e-url').value.trim(),
      });
      editId = null;
      render();
      toast('✅ 変更しました');
      return;
    }
    if (btn.dataset.lk === 'del') {
      const l = links.find(x => x.id === id);
      if (!confirm(`「${l?.label || 'このリンク'}」を削除しますか？`)) return;
      links = await api('DELETE', `/api/links/${id}`);
      render();
      toast('削除しました');
    }
  });

  document.addEventListener('keydown', e => {
    if (e.key === 'Escape' && !overlay.hidden) close();
  });

  document.getElementById('btn-links')?.addEventListener('click', open);

  // ?links=1 で直接開く（共有リンク一覧へのディープリンク）
  if (new URLSearchParams(location.search).get('links') === '1') open();
})();
