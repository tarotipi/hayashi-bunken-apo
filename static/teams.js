'use strict';
/* 班のデコレーション（名前・テーマ色・アイコン・カバー画像）
   文献管理・アポ管理の両ページ共通の自己完結モジュール。
   - 起動時に /api/teams を読み、CSS変数(--a等)と班名をページに反映
   - サイドバーの「🎨 班デザイン」でモーダルを開き、班ごとに編集＋ライブプレビュー
   window.Teams で他スクリプト（main.js / appt.js）から班名・色・バナーHTMLを参照できる */

window.Teams = (function () {
  const HANS = ['D'];  // A〜C班は使わないため表示から除外（データ・APIはA〜D対応のまま）
  const DEFAULTS = { A: '#3b82f6', B: '#22c55e', C: '#f97316', D: '#a855f7' };
  let teams = {};   // han -> {name, header_color, icon_ext, cover_ext, cover_pos}
  let editHan = 'D';
  const listeners = [];

  const esc = s => String(s ?? '').replace(/[&<>"']/g,
    c => ({ '&':'&amp;', '<':'&lt;', '>':'&gt;', '"':'&quot;', "'":'&#39;' }[c]));
  function toast(msg) {
    const t = document.getElementById('toast');
    if (!t) return;
    t.textContent = msg; t.classList.add('show');
    clearTimeout(toast._t); toast._t = setTimeout(() => t.classList.remove('show'), 2500);
  }

  const name = han => teams[han]?.name || `${han}班`;
  /* 白文字を載せても読める色か（白とのコントラスト比）。白や薄い黄色などを選ぶと
     チップ・バナー・班バッジが背景に溶けて「アプリが白くなる」ため、その場合は既定色に戻す */
  function isTooLight(hex) {
    const m = /^#?([0-9a-f]{6})$/i.exec(String(hex || '').trim());
    if (!m) return true;   // 色として解釈できない値も使わない
    const [r, g, b] = [0, 2, 4].map(i => {
      const v = parseInt(m[1].slice(i, i + 2), 16) / 255;
      return v <= 0.03928 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4);
    });
    const lum = 0.2126 * r + 0.7152 * g + 0.0722 * b;
    return 1.05 / (lum + 0.05) < 1.6;
  }
  const fallbackColor = han => DEFAULTS[han] || '#64748b';
  const color = han => {
    const c = teams[han]?.color;
    return c && !isTooLight(c) ? c : fallbackColor(han);
  };
  const iconUrl = han => teams[han]?.icon_ext ? `/team-assets/${han}_icon.${teams[han].icon_ext}` : '';
  const coverUrl = han => teams[han]?.cover_ext ? `/team-assets/${han}_cover.${teams[han].cover_ext}` : '';
  const coverPos = han => teams[han]?.cover_pos ?? 50;

  /* 特定班フィルター中に一覧上部へ出すバナーHTML（該当なしは空文字） */
  function bannerHTML(han) {
    if (!HANS.includes(han)) return '';
    const t = teams[han] || {};
    const cover = coverUrl(han);
    const icon = iconUrl(han);
    const c = color(han);
    const bg = cover
      ? `background-image:linear-gradient(rgba(0,0,0,.15),rgba(0,0,0,.35)),url('${cover}');background-position:center ${coverPos(han)}%`
      : `background:linear-gradient(120deg, ${c}, ${c}bb)`;
    return `<div class="team-banner ${cover ? 'has-cover' : ''}" style="${bg}">
      ${icon ? `<img class="team-banner-icon" src="${esc(icon)}" alt="">` : `<span class="team-banner-icon ph" style="background:${c}">${esc(han)}</span>`}
      <span class="team-banner-name">${esc(name(han))}</span>
    </div>`;
  }

  /* CSS変数と班名をページ全体へ反映 */
  function applyToPage() {
    const root = document.documentElement.style;
    HANS.forEach(h => root.setProperty(`--${h.toLowerCase()}`, color(h)));
    // フィルターチップの表示名（data-han の丸ボタン群）
    document.querySelectorAll('.filter-btn[data-han]').forEach(btn => {
      const h = btn.dataset.han;
      if (HANS.includes(h)) { btn.textContent = name(h); btn.title = `${h}班`; }
    });
    listeners.forEach(fn => { try { fn(); } catch {} });
  }

  function onChange(fn) { listeners.push(fn); }

  async function load() {
    try {
      const arr = await (await fetch('/api/teams')).json();
      teams = {};
      arr.forEach(t => { teams[t.han] = { ...t, color: t.header_color }; });
      applyToPage();
    } catch {}
  }

  /* ══ 設定モーダル ══ */
  const overlay = document.createElement('div');
  overlay.className = 'modal-overlay';
  overlay.id = 'teams-modal';
  overlay.hidden = true;
  document.body.appendChild(overlay);

  function fieldVal(id) { return overlay.querySelector(id)?.value || ''; }

  function renderModal() {
    const t = teams[editHan] || {};
    const c = color(editHan);
    overlay.innerHTML = `
    <div class="modal modal-detail">
      <div class="detail-toprow">
        <span class="detail-title" style="font-size:16px">🎨 班のデザイン</span>
        <button class="detail-close" data-tact="close" title="閉じる">✕</button>
      </div>
      <div class="filters" id="team-tabs" style="margin:6px 0 14px">
        ${HANS.map(h => `<button class="filter-btn ${h === editHan ? 'active' : ''}" data-team-tab="${h}"
          style="${h === editHan ? `background:${color(h)};color:#fff` : ''}">${esc(name(h))}</button>`).join('')}
      </div>

      <div class="team-edit-grid">
        <div class="team-edit-fields">
          <label class="modal-label">班の名前</label>
          <input id="tm-name" value="${esc(t.name || editHan + '班')}" placeholder="${editHan}班 / ○○チーム">
          <label class="modal-label">テーマ色</label>
          <div class="color-row">
            <input type="color" id="tm-color" value="${c}">
            <span class="color-hex">${esc(c)}</span>
          </div>
          <label class="modal-label">アイコン画像</label>
          <div class="asset-row">
            ${iconUrl(editHan) ? `<img class="asset-thumb" src="${iconUrl(editHan)}?t=${Date.now()}">` : '<span class="asset-thumb ph">なし</span>'}
            <button class="btn-plain" data-tact="pick-icon">画像を選ぶ</button>
            ${iconUrl(editHan) ? '<button class="btn-icon danger" data-tact="del-icon">削除</button>' : ''}
          </div>
          <label class="modal-label">カバー画像</label>
          <div class="asset-row">
            ${coverUrl(editHan) ? `<img class="asset-thumb wide" src="${coverUrl(editHan)}?t=${Date.now()}">` : '<span class="asset-thumb wide ph">なし</span>'}
            <button class="btn-plain" data-tact="pick-cover">画像を選ぶ</button>
            ${coverUrl(editHan) ? '<button class="btn-icon danger" data-tact="del-cover">削除</button>' : ''}
          </div>
          ${coverUrl(editHan) ? `
            <label class="modal-label">カバーの表示位置（上下）</label>
            <input type="range" id="tm-cover-pos" min="0" max="100" value="${coverPos(editHan)}">` : ''}
        </div>

        <div class="team-preview">
          <div class="team-preview-label">プレビュー</div>
          <div id="tm-preview-banner"></div>
          <div class="tm-preview-chip" id="tm-preview-chip"></div>
          <div class="tm-preview-card" id="tm-preview-card"></div>
        </div>
      </div>

      <div class="modal-actions" style="margin-top:14px">
        <span class="modal-hint" style="margin:0 auto 0 0">名前・色は入力すると自動保存されます</span>
        <button class="btn-plain" data-tact="close">閉じる</button>
      </div>
    </div>
    <input type="file" id="tm-file" accept="image/png,image/jpeg,image/webp" hidden>`;
    updatePreview();
  }

  // プレビューは「保存前の入力値」で描く（ライブ反映）
  function previewTeam() {
    return {
      name: fieldVal('#tm-name') || `${editHan}班`,
      color: isTooLight(fieldVal('#tm-color')) ? color(editHan) : fieldVal('#tm-color'),
      icon: iconUrl(editHan),
      cover: coverUrl(editHan),
      pos: overlay.querySelector('#tm-cover-pos')?.value ?? coverPos(editHan),
    };
  }
  function updatePreview() {
    const p = previewTeam();
    const bg = p.cover
      ? `background-image:linear-gradient(rgba(0,0,0,.15),rgba(0,0,0,.35)),url('${p.cover}');background-position:center ${p.pos}%`
      : `background:linear-gradient(120deg, ${p.color}, ${p.color}bb)`;
    overlay.querySelector('#tm-preview-banner').innerHTML =
      `<div class="team-banner ${p.cover ? 'has-cover' : ''}" style="${bg}">
        ${p.icon ? `<img class="team-banner-icon" src="${esc(p.icon)}?t=${Date.now()}" alt="">` : `<span class="team-banner-icon ph" style="background:${p.color}">${esc(editHan)}</span>`}
        <span class="team-banner-name">${esc(p.name)}</span>
      </div>`;
    const chip = overlay.querySelector('#tm-preview-chip');
    chip.textContent = p.name;
    chip.style.background = p.color; chip.style.color = '#fff';
    const card = overlay.querySelector('#tm-preview-card');
    card.style.borderLeftColor = p.color;
    card.innerHTML = `<span class="han-badge" style="background:${p.color}">${editHan}</span>
      <span style="font-size:12.5px">サンプルカード：${esc(p.name)}の論文がこう表示されます</span>`;
  }

  let uploadKind = null;
  overlay.addEventListener('click', async e => {
    if (e.target === overlay) { close(); return; }
    const tab = e.target.closest('[data-team-tab]');
    if (tab) { editHan = tab.dataset.teamTab; renderModal(); return; }
    const act = e.target.closest('[data-tact]')?.dataset.tact;
    if (act === 'close') { close(); return; }
    if (act === 'pick-icon' || act === 'pick-cover') {
      uploadKind = act === 'pick-icon' ? 'icon' : 'cover';
      overlay.querySelector('#tm-file').click();
      return;
    }
    if (act === 'del-icon' || act === 'del-cover') {
      const kind = act === 'del-icon' ? 'icon' : 'cover';
      await apiTeams('DELETE', `/api/teams/${editHan}/${kind}`);
      renderModal(); applyToPage();
      return;
    }
  });

  overlay.addEventListener('input', async e => {
    if (e.target.id === 'tm-name' || e.target.id === 'tm-color' || e.target.id === 'tm-cover-pos') {
      if (e.target.id === 'tm-color') {
        const hex = overlay.querySelector('.color-hex');
        if (hex) hex.textContent = e.target.value;
      }
      updatePreview();
      saveMeta();
    }
  });

  const saveMeta = (function () {
    let t;
    return function () {
      clearTimeout(t);
      t = setTimeout(async () => {
        const picked = fieldVal('#tm-color');
        const tooLight = isTooLight(picked);
        if (tooLight) toast('⚠️ 薄すぎる色は白い文字が読めなくなるため使えません。濃い色を選んでください');
        await apiTeams('PATCH', `/api/teams/${editHan}`, {
          name: fieldVal('#tm-name'),
          header_color: tooLight ? color(editHan) : picked,
          cover_pos: Number(overlay.querySelector('#tm-cover-pos')?.value ?? coverPos(editHan)),
        });
        applyToPage();
        // タブの色/名前も更新
        overlay.querySelectorAll('[data-team-tab]').forEach(b => {
          const h = b.dataset.teamTab;
          b.textContent = name(h);
          if (h === editHan) { b.style.background = color(h); b.style.color = '#fff'; }
        });
      }, 500);
    };
  })();

  overlay.addEventListener('change', async e => {
    if (e.target.id === 'tm-file' && e.target.files.length && uploadKind) {
      const fd = new FormData();
      fd.append('image', e.target.files[0]);
      try {
        const res = await fetch(`/api/teams/${editHan}/${uploadKind}`, { method: 'POST', body: fd });
        const d = await res.json();
        if (!res.ok) { toast(`❌ ${d.error || 'アップロード失敗'}`); return; }
        d.forEach(x => { teams[x.han] = { ...x, color: x.header_color }; });
        renderModal(); applyToPage();
        toast('✅ 画像を設定しました');
      } catch (err) { toast(`❌ ${err.message}`); }
      e.target.value = '';
    }
  });

  async function apiTeams(method, path, body) {
    const res = await fetch(path, {
      method, headers: body ? { 'Content-Type': 'application/json' } : undefined,
      body: body ? JSON.stringify(body) : undefined,
    });
    if (res.ok) {
      const arr = await res.json();
      teams = {};
      arr.forEach(t => { teams[t.han] = { ...t, color: t.header_color }; });
    }
  }

  function open() { renderModal(); overlay.hidden = false; }
  function close() { overlay.hidden = true; }

  document.addEventListener('keydown', e => { if (e.key === 'Escape' && !overlay.hidden) close(); });
  document.getElementById('btn-team-design')?.addEventListener('click', open);

  // ?design=1 で班デザインを直接開く（設定へのディープリンク）
  if (new URLSearchParams(location.search).get('design') === '1') {
    load().then(() => open());
  } else {
    load();
  }
  return { name, color, iconUrl, coverUrl, bannerHTML, onChange, open, HANS };
})();
