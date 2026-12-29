'use strict';

/* ══ 状態 ═══════════════════════════════════════════════════════════ */
let papers = [];        // 通常一覧（軽量。詳細を開くとフルに拡充）
let trashPapers = [];   // ゴミ箱一覧
let trashMode = false;
let currentHan = 'D';  // D班しかないため「すべて」フィルターは廃止
let searchQuery = '';
let sortKey = localStorage.getItem('sort_key') || 'added_desc';
let viewMode = localStorage.getItem('view_mode') || 'list';
let analysisMode = localStorage.getItem('analysis_mode') || 'full';  // full | light
let detailId = null;
let metaEditing = false;  // 詳細のメタデータ編集モード
let citeEditing = false;  // 詳細の引用文字列編集モード（自由入力）

const cardsEl  = document.getElementById('cards');
const statusEl = document.getElementById('upload-status');
const HANS = ['D'];  // A〜C班は使わないため表示から除外（データ・APIはA〜D対応のまま）
const KIND_LABELS = { news: '📰 ニュース記事', blog: '✍️ ブログ', corporate: '🏢 企業・団体サイト', other: '🌐 Webページ' };
const MARKERS = ['#ef4444', '#f97316', '#eab308', '#22c55e', '#3b82f6', '#a855f7'];  // サーバの許可色と一致

/* ══ ユーティリティ ═════════════════════════════════════════════════ */
function escapeHtml(s) {
  return String(s ?? '').replace(/[&<>"']/g,
    c => ({ '&':'&amp;', '<':'&lt;', '>':'&gt;', '"':'&quot;', "'":'&#39;' }[c]));
}
/* href属性に埋め込んで安全なURLか判定する。javascript:/data:等のスキームは
   escapeHtmlだけでは防げず、クリック時にコード実行されてしまうため別途必須。
   許可スキーム以外は "#" を返し、クリックしても何も起きないようにする */
function safeHref(url) {
  const u = String(url ?? '').trim();
  if (/^(https?:|mailto:)/i.test(u)) return escapeHtml(u);
  if (/^\/\//.test(u)) return escapeHtml('https:' + u);  // プロトコル相対URL
  if (u && !/^[a-z][a-z0-9+.-]*:/i.test(u)) return escapeHtml(u);  // スキーム無しの相対/絶対パス
  return '#';
}
function debounce(fn, ms) {
  let t; return (...a) => { clearTimeout(t); t = setTimeout(() => fn(...a), ms); };
}
function showToast(msg) {
  const t = document.getElementById('toast');
  t.textContent = msg;
  t.classList.add('show');
  clearTimeout(showToast._t);
  showToast._t = setTimeout(() => t.classList.remove('show'), 2500);
}
function setStatus(msg, isErr = false) {
  statusEl.textContent = msg;
  statusEl.className = 'upload-status' + (isErr ? ' err' : '');
  clearTimeout(setStatus._t);
  if (msg && !isErr) setStatus._t = setTimeout(() => { statusEl.textContent = ''; }, 5000);
}
const apiKey = () => localStorage.getItem('gemini_api_key') || '';
const findPaper = id => papers.find(x => x.id === id) || trashPapers.find(x => x.id === id);

function hl(s) {
  const esc = escapeHtml(s);
  if (!searchQuery) return esc;
  const q = escapeHtml(searchQuery).replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
  return esc.replace(new RegExp(`(${q})`, 'gi'), '<mark>$1</mark>');
}

/* ══ データ取得 ═════════════════════════════════════════════════════ */
async function loadPapers() {
  const res = await fetch('/api/papers?light=1');
  papers = (await res.json()).reverse();
  renderAll();
}
async function loadTrash() {
  const res = await fetch('/api/papers?trash=1&light=1');
  trashPapers = (await res.json()).reverse();
}
async function fetchFull(id) {
  const res = await fetch(`/api/papers/${id}`);
  if (!res.ok) throw new Error('取得に失敗しました');
  const full = await res.json();
  const p = findPaper(id);
  if (p) { Object.assign(p, full, { _full: true }); return p; }
  return { ...full, _full: true };
}

/* ══ フィルター・ソート ═════════════════════════════════════════════ */
// 著者順は整形済みの参考文献文字列で比較する（Geminiが "Max Friedrich" のように
// 名→姓で返しても表記は "Friedrich, M." なので、表示と並び順が一致する）
const firstAuthor = p => ((p.reference || '').trim() || (p.meta.authors || [])[0] || 'zzz').toLowerCase();
const SORTS = {
  added_desc: (a, b) => (b.added_at || '').localeCompare(a.added_at || ''),
  added_asc:  (a, b) => (a.added_at || '').localeCompare(b.added_at || ''),
  year_desc:  (a, b) => (b.meta.year || '0').localeCompare(a.meta.year || '0'),
  year_asc:   (a, b) => (a.meta.year || '9999').localeCompare(b.meta.year || '9999'),
  author_asc: (a, b) => firstAuthor(a).localeCompare(firstAuthor(b)),
  title_asc:  (a, b) => (a.meta.title || '').toLowerCase().localeCompare((b.meta.title || '').toLowerCase()),
};

function visiblePapers() {
  const src = trashMode ? trashPapers : papers;
  const q = searchQuery.toLowerCase();
  const list = src.filter(p => {
    if (currentHan !== 'all' && p.han !== currentHan) return false;
    if (!q) return true;
    const m = p.meta || {}, a = p.analysis || {};
    const hay = [m.title, (m.authors || []).join(' '), (m.keywords || []).join(' '),
                 a.theme_oneword, (p.tags || []).join(' '), p.memo,
                 Object.values(p.notes || {}).join(' ')].join(' ').toLowerCase();
    return hay.includes(q);
  });
  return list.sort(SORTS[sortKey] || SORTS.added_desc);
}

/* ══ 一覧レンダリング ═══════════════════════════════════════════════ */
function renderAll() {
  const list = visiblePapers();
  const label = document.getElementById('count-label');
  label.textContent = trashMode
    ? `🗑 ゴミ箱 ${trashPapers.length}件`
    : `${papers.length}本` + (list.length !== papers.length ? `（表示 ${list.length}）` : '');

  document.getElementById('btn-trash').classList.toggle('active', trashMode);
  updateUploadGate();

  // 特定班フィルター中は班バナーを表示
  const bannerEl = document.getElementById('team-banner');
  if (bannerEl) {
    bannerEl.innerHTML = (!trashMode && window.Teams && HANS.includes(currentHan))
      ? window.Teams.bannerHTML(currentHan) : '';
  }

  cardsEl.className = viewMode === 'gallery' ? 'view-gallery' : 'view-list';
  if (list.length === 0) {
    cardsEl.innerHTML = `<div class="empty">${trashMode ? 'ゴミ箱は空です。'
      : papers.length === 0 ? '論文がありません。PDFまたはURLを追加してください。'
      : '条件に合う論文がありません。'}</div>`;
    return;
  }
  cardsEl.innerHTML = list.map(p => viewMode === 'gallery' ? tileHTML(p) : rowHTML(p)).join('');
}

function refreshItem(p) {
  const el = document.getElementById(`item-${p.id}`);
  if (!el) { renderAll(); return; }
  el.outerHTML = viewMode === 'gallery' ? tileHTML(p) : rowHTML(p);
}

function thumbHTML(p, cls) {
  if (p.has_pdf) {
    return `<img class="${cls}" src="/thumbs/${p.id}.png" loading="lazy" alt="" data-open="${p.id}">`;
  }
  const a = p.analysis || {};
  const sub = a.theme_oneword || (p.meta.title || '').slice(0, 12);
  if (a.emoji) {
    return `<div class="${cls} ph han-bg-${escapeHtml(p.han)}" data-open="${p.id}">
      <span class="ph-emoji">${escapeHtml(a.emoji)}</span><span class="ph-sub">${escapeHtml(sub)}</span></div>`;
  }
  return `<div class="${cls} ph han-bg-${escapeHtml(p.han)}" data-open="${p.id}">${escapeHtml(sub || '📄')}</div>`;
}

function tagChips(p) {
  return (p.tags || []).slice(0, 2).map(t => `<span class="tag-chip">${hl(t)}</span>`).join('');
}

function markerHTML(p) {
  const c = p.marker || '';
  return `<button class="marker-dot ${c ? 'on' : ''}" data-action="marker" data-id="${p.id}"
    style="${c ? `--mk:${escapeHtml(c)}` : ''}" title="色マーカー"></button>`;
}

function statusChip(p) {
  if (p._analyzing || p.status === 'processing') return '<span class="processing-chip">解析中</span>';
  if (p.status === 'error') return '<span class="error-chip" title="解析に失敗しました">❌</span>';
  return '';
}

function actionsHTML(p) {
  if (trashMode) {
    return `
      <button class="btn-icon" data-action="restore" data-id="${p.id}">♻️ 復元</button>
      <button class="btn-icon danger" data-action="purge" data-id="${p.id}">完全削除</button>`;
  }
  return `
    ${markerHTML(p)}
    <button class="btn-icon" data-action="copy-intext" data-id="${p.id}" title="本文中引用をコピー">📋 引用</button>
    <button class="btn-icon" data-action="copy-ref" data-id="${p.id}" title="参考文献をコピー">📑 文献</button>
    <button class="btn-icon danger" data-action="trash" data-id="${p.id}" title="ゴミ箱へ移動">🗑</button>`;
}

function rowHTML(p) {
  const m = p.meta || {};
  const authors = (m.authors || []).slice(0, 3).join(', ') + ((m.authors || []).length > 3 ? ', et al.' : '');
  const sub = [authors, m.journal, m.year ? `(${m.year})` : ''].filter(Boolean).join(' · ');
  return `
<div class="row ${p.status === 'error' ? 'error' : ''} ${p.marker ? 'has-marker' : ''}" id="item-${p.id}"
  style="${p.marker ? `--mk:${escapeHtml(p.marker)}` : ''}">
  ${thumbHTML(p, 'row-thumb')}
  <div class="row-main">
    <div class="row-title" data-open="${p.id}">${m.title ? hl(m.title) : (p.status === 'processing' ? '解析中...' : 'タイトル不明')}</div>
    <div class="row-sub">${tagChips(p)}${hl(sub)}</div>
  </div>
  <span class="han-badge han-${escapeHtml(p.han)}">${escapeHtml(p.han || '?')}</span>
  ${statusChip(p)}
  <div class="row-actions">${actionsHTML(p)}</div>
</div>`;
}

function tileHTML(p) {
  const m = p.meta || {};
  return `
<div class="tile ${p.status === 'error' ? 'error' : ''} ${p.marker ? 'has-marker' : ''}" id="item-${p.id}"
  style="${p.marker ? `--mk:${escapeHtml(p.marker)}` : ''}">
  ${thumbHTML(p, 'tile-thumb')}
  <div class="tile-body">
    <div class="tile-top">
      <span class="han-badge han-${escapeHtml(p.han)}">${escapeHtml(p.han || '?')}</span>
      <span class="tile-year">${escapeHtml(m.year || '')}</span>
      ${statusChip(p)}
    </div>
    <div class="tile-title" data-open="${p.id}">${m.title ? hl(m.title) : (p.status === 'processing' ? '解析中...' : 'タイトル不明')}</div>
    ${(p.tags || []).length ? `<div>${tagChips(p)}</div>` : ''}
    <div class="tile-actions">${actionsHTML(p)}</div>
  </div>
</div>`;
}

/* ══ 詳細モーダル ═══════════════════════════════════════════════════ */
const SECTION_DEFS = [
  ['abstract_analysis',      '要旨分析'],
  ['argument_structure',     '主張構造（なぜ→なぜ）'],
  ['paragraph_by_paragraph', 'パラグラフ別分析'],
  ['methodology',            '方法論'],
  ['conclusion',             '結論と展望'],
  ['highlights',             'ハイライト（発見・意外な点）'],
  ['critical_evaluation',    '批判的検討（限界・反論）'],
];
function currentTab() {
  const t = localStorage.getItem('card_view') || 'memo';
  return t === 'summary' ? 'memo' : t;  // 旧値の読み替え
}

async function openDetail(id) {
  detailId = id;
  metaEditing = false;
  citeEditing = false;
  const modal = document.getElementById('detail-modal');
  modal.hidden = false;
  renderDetail();
  const p = findPaper(id);
  if (p && !p._full && p.status !== 'processing') {
    try { await fetchFull(id); if (detailId === id) renderDetail(); }
    catch (e) { showToast(`❌ ${e.message}`); }
  }
}
function closeDetail() {
  detailId = null;
  metaEditing = false;
  citeEditing = false;
  document.getElementById('detail-modal').hidden = true;
}

function renderDetail() {
  const p = detailId && findPaper(detailId);
  if (!p) { closeDetail(); return; }
  renderDetailHead(p);
  renderDetailTabs();
  renderDetailBody(p);
}

function renderDetailHead(p) {
  const m = p.meta || {};
  const authors = (m.authors || []).join(', ');
  const sub = [authors, m.journal, m.year ? `(${m.year})` : ''].filter(Boolean).join(' · ');
  const tags = (p.tags || []).map(t => `<span class="tag-chip">${escapeHtml(t)}</span>`).join('');
  document.getElementById('detail-head').innerHTML = `
    <div class="detail-toprow">
      <select class="han-select-sm" id="detail-han">
        ${HANS.map(h => `<option value="${h}" ${p.han === h ? 'selected' : ''}>${h}班</option>`).join('')}
      </select>
      ${statusChip(p)}
      ${p.has_pdf ? `<a class="btn-pdf" href="/api/papers/${p.id}/pdf" target="_blank" rel="noopener">📖 PDFを開く</a>` : ''}
      ${trashMode
        ? `<button class="btn-icon" data-action="restore" data-id="${p.id}">♻️ 復元</button>`
        : `<button class="btn-icon danger" data-action="trash" data-id="${p.id}">🗑 ゴミ箱へ</button>`}
      <button class="detail-close" id="detail-close" title="閉じる">✕</button>
    </div>
    <div class="detail-title">${escapeHtml(m.title || 'タイトル不明')}</div>
    <div class="detail-sub">${escapeHtml(sub)}</div>
    <div style="margin-top:6px" id="detail-tags">
      ${tags}<button class="btn-mini" data-action="edit-tags" data-id="${p.id}" title="タグを編集">✏️</button>
    </div>
    ${p._error ? `<div class="error-banner">❌ ${escapeHtml(p._error)}</div>` : ''}`;
}

function renderDetailTabs() {
  document.querySelectorAll('#detail-tabs .ctab').forEach(b =>
    b.classList.toggle('active', b.dataset.tab === currentTab()));
}

function renderDetailBody(p, force = false) {
  // メモ入力中のSSE再描画で入力を失わないようにガード
  const active = document.activeElement;
  if (!force && active && (active.classList.contains('memo') || active.classList.contains('cite-textarea'))) return;
  const tab = currentTab();
  const body = document.getElementById('detail-body');
  body.innerHTML = tab === 'memo' ? memoView(p) : tab === 'full' ? fullView(p) : citeView(p);
}

/* メモタブ：テーマ＋短い要約＋メモ3枠（事実 / 疑問 / やること）
   保存キー: memo=papersのmemo列、question・todo=notes JSON。
   3枠目は旧relation（＝関連性）を廃して todo に改名（関連文献は下の links 機能が担う） */
const MEMO_FIELDS = [
  ['memo',     '事実'],
  ['question', '疑問'],
  ['todo',     'やること'],
];

function memoView(p) {
  const m = p.meta || {}, a = p.analysis || {};
  let html = '';
  if (a.theme_oneword) html += `<span class="theme-chip">${escapeHtml(a.theme_oneword)}</span>`;
  const summary = a.simple_summary || m.summary_ja;
  if (summary) {
    html += `<div class="summary">${escapeHtml(summary)}</div>
      <div style="margin:8px 0 4px">
        <button class="btn-icon" data-action="copy-summary" data-id="${p.id}">📋 要約をコピー</button>
      </div>`;
  } else if (p.status === 'processing' || !p._full) {
    html += `<div class="skel"></div><div class="skel" style="width:80%"></div>`;
  }
  if (Array.isArray(a.key_facts) && a.key_facts.length) {
    html += `<div class="section-body">` +
      a.key_facts.map(f => `・${escapeHtml(f)}`).join('\n') + `</div>`;
  }
  html += MEMO_FIELDS.map(([field, label]) => {
    const val = field === 'memo' ? (p.memo || '') : ((p.notes || {})[field] || '');
    // 事実(memo)のみ: 文章を選択してダブルクリックすると論文本文の引用を紐付けられる
    const hasQuote = field === 'memo' && !!((p.notes || {}).quote || '').trim();
    const indicator = hasQuote
      ? `<button class="btn-mini" data-action="quote-open" data-id="${p.id}" title="紐付けた原文を見る">📎 原文</button>` : '';
    return `
      <div class="memo-label">${label}${indicator}</div>
      <textarea class="memo" data-field="${field}" data-id="${p.id}"
        ${field === 'memo' ? 'data-quote-trigger="1" title="文章を選んでダブルクリックすると論文本文の引用を貼り付けられます"' : ''}
      >${escapeHtml(val)}</textarea>`;
  }).join('');
  html += `<div class="memo-hint">自動保存（Ctrl+Enterで即時保存）・事実はダブルクリックで根拠となる原文を貼り付けられます</div>`;
  html += linksView(p);
  return html;
}

/* 関連文献（資料同士のつながり）
   pid → target_id の片方向で保存し（例:「この文献の参考文献に載っていた」）、
   逆向き（この文献を参照している文献）はDBに持たず一覧から算出する。
   リンクにはタイトルのスナップショットも入っているので、相手がゴミ箱にあっても名前は出る */
const paperTitleOf = p => (p && p.meta && p.meta.title) || '(無題)';

function backlinksFor(id) {
  return papers
    .filter(p => p.id !== id && (p.links || []).some(l => l.id === id))
    .map(p => ({ from: p, note: ((p.links || []).find(l => l.id === id) || {}).note || '' }));
}

function linksView(p) {
  const outgoing = p.links || [];
  const backlinks = backlinksFor(p.id);
  let html = `<div class="section-block" id="detail-links"><h4>関連文献
      <button class="btn-mini" data-action="link-add-open" data-id="${p.id}" title="他の文献との関連を追加します（例: この文献の参考文献に載っていた）">＋ 関連付ける</button>
    </h4>`;
  if (outgoing.length) {
    html += `<ul class="link-list">` + outgoing.map(l => {
      const lp = findPaper(l.id);  // 一覧に居れば開ける。居なければ保存時のタイトルを出す
      const title = lp ? paperTitleOf(lp) : (l.title || '(無題)');
      return `<li>
        <button class="link-chip-title" ${lp ? `data-open="${l.id}"` : 'disabled title="ゴミ箱にあるか削除された文献です"'}>${escapeHtml(title)}</button>
        ${l.note ? `<span class="link-note">${escapeHtml(l.note)}</span>` : ''}
        <button class="btn-mini" data-action="link-remove" data-id="${p.id}" data-target="${l.id}" title="関連付けを解除">✕</button>
      </li>`;
    }).join('') + `</ul>`;
  }
  if (backlinks.length) {
    html += `<div class="memo-label">この文献を参照している文献</div>
      <ul class="link-list backlinks">` + backlinks.map(({ from, note }) => `<li>
        <button class="link-chip-title" data-open="${from.id}">${escapeHtml(paperTitleOf(from))}</button>
        ${note ? `<span class="link-note">${escapeHtml(note)}</span>` : ''}
      </li>`).join('') + `</ul>`;
  }
  if (!outgoing.length && !backlinks.length) {
    html += `<div class="memo-hint">まだ関連付けられた文献はありません</div>`;
  }
  html += `</div>`;
  return html;
}

async function addLink(id, targetId, note) {
  const res = await fetch(`/api/papers/${id}/links`, {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ target_id: targetId, note }),
  });
  const d = await res.json();
  if (!res.ok) { showToast(d.error || '関連付けに失敗しました'); return; }
  const p = findPaper(id);
  if (p) p.links = d.links;
  if (detailId === id) renderDetailBody(p, true);
  showToast('関連付けを追加しました');
}

async function removeLink(id, targetId) {
  const res = await fetch(`/api/papers/${id}/links/${targetId}`, { method: 'DELETE' });
  const d = await res.json();
  if (!res.ok) { showToast(d.error || '解除に失敗しました'); return; }
  const p = findPaper(id);
  if (p) p.links = d.links || [];
  if (detailId === id) renderDetailBody(p, true);
  showToast('関連付けを解除しました');
}

function openLinkAddPopover(anchorEl, id) {
  document.querySelector('.link-pop')?.remove();
  const pop = document.createElement('div');
  pop.className = 'link-pop';
  pop.innerHTML = `
    <div class="cite-label">関連付ける文献を検索</div>
    <input type="text" id="link-search-input" placeholder="タイトルで検索" autocomplete="off">
    <div id="link-search-results" class="link-search-results"></div>
    <div id="link-note-area" hidden>
      <div class="cite-label">関連の内容（例: 参考文献に載っていた）</div>
      <textarea class="cite-textarea" id="link-note-text" rows="2" placeholder="メモ（任意）"></textarea>
      <div class="meta-form-actions">
        <button class="btn-primary" id="link-pop-save">追加</button>
        <button class="btn-plain" id="link-pop-close">閉じる</button>
      </div>
    </div>`;
  document.body.appendChild(pop);
  const r = anchorEl.getBoundingClientRect();
  pop.style.top = `${window.scrollY + r.bottom + 4}px`;
  pop.style.left = `${window.scrollX + Math.min(r.left, window.innerWidth - pop.offsetWidth - 12)}px`;

  let selectedId = null;
  const searchInput = document.getElementById('link-search-input');
  const results = document.getElementById('link-search-results');
  const noteArea = document.getElementById('link-note-area');
  searchInput.focus();

  function renderResults() {
    const q = searchInput.value.trim().toLowerCase();
    const existing = new Set(((findPaper(id) || {}).links || []).map(l => l.id));
    const candidates = papers.filter(cand => cand.id !== id && !existing.has(cand.id)
      && (!q || ((cand.meta || {}).title || '').toLowerCase().includes(q))).slice(0, 8);
    results.innerHTML = candidates.map(cand => `
      <div class="link-search-item" data-pick="${cand.id}">${escapeHtml(paperTitleOf(cand))}</div>
    `).join('') || `<div class="memo-hint">${q ? '該当する文献がありません' : '関連付けできる文献がありません'}</div>`;
  }
  renderResults();
  searchInput.addEventListener('input', renderResults);
  results.addEventListener('click', e => {
    const item = e.target.closest('[data-pick]');
    if (!item) return;
    selectedId = item.dataset.pick;
    results.querySelectorAll('.link-search-item').forEach(x => x.classList.remove('picked'));
    item.classList.add('picked');
    noteArea.hidden = false;
    document.getElementById('link-note-text').focus();
  });

  const close = () => { pop.remove(); document.removeEventListener('click', onDoc, true); };
  const onDoc = (e) => { if (!pop.contains(e.target)) close(); };
  setTimeout(() => document.addEventListener('click', onDoc, true), 0);
  document.getElementById('link-pop-close').addEventListener('click', close);
  document.getElementById('link-pop-save').addEventListener('click', () => {
    if (!selectedId) { showToast('関連付ける文献を選んでください'); return; }
    addLink(id, selectedId, document.getElementById('link-note-text').value.trim());
    close();
  });
}

/* フルタブ：メタデータ（編集可）＋ 論文=9セクション / 非論文=要点 */
const UNKNOWN = '<span class="unknown">不明</span>';
const dd = v => v ? escapeHtml(String(v)) : UNKNOWN;

// author_kana（第1著者の読み）は日本語文献の「あいうえお順」に使う。英語文献では出さない
const META_EDIT_FIELDS = [
  ['title', 'タイトル'], ['authors', '著者（カンマ区切り）'],
  ['author_kana', '第1著者の読み', 'ja'], ['year', '出版年'],
  ['journal', '誌名 / 収録書名'], ['editor', '編者（編書論文のみ）'],
  ['series', 'シリーズ（Working Paper・学位論文）'],
  ['place', '出版地'], ['publisher', '出版社・発行組織'],
  ['volume', '巻'], ['issue', '号'],
  ['pages', 'ページ'], ['url', 'URL'],
];

// 参考文献の書式（ガイド 2.2 / 3.2）
const SOURCE_TYPES = [
  ['journal', 'ジャーナル論文'], ['book', '本（単著・共著）'],
  ['chapter', '編書論文（本の一章）'], ['report', '調査報告書'],
  ['working_paper', 'Working Paper / Discussion Paper'], ['thesis', '学位論文'],
  ['webpage', 'Webページ'], ['database', 'オンラインデータベース'],
  ['news', 'Webニュース'],
];

function metaBlock(p) {
  const m = p.meta || {}, a = p.analysis || {};
  const isJa = isJaPaper(p);
  if (metaEditing) {
    return `<div class="section-block"><h4>メタデータを編集</h4>
      <div class="meta-form">` +
      META_EDIT_FIELDS.filter(([, , onlyJa]) => !onlyJa || isJa).map(([k, label]) => {
        const val = k === 'authors' ? (m.authors || []).join(', ') : (m[k] || '');
        const ph = k === 'author_kana' ? ' placeholder="ひらがな（例: さいとう / がいむしょう）"' : '';
        return `<label>${label}</label><input data-meta-key="${k}"${ph} value="${escapeHtml(val)}">`;
      }).join('') +
      `<label>種別</label>
       <select data-meta-key="source_type">
         ${SOURCE_TYPES.map(([t, lbl]) =>
           `<option value="${t}" ${m.source_type === t ? 'selected' : ''}>${lbl}</option>`).join('')}
       </select>
       <div class="meta-form-actions">
         <button class="btn-primary" data-action="meta-save" data-id="${p.id}">保存</button>
         <button class="btn-plain" data-action="meta-cancel">キャンセル</button>
         <button class="btn-icon" data-action="enrich" data-id="${p.id}"
           title="不明の項目をAIがGoogle検索で調べて補完します">${p._enriching ? '⏳ 調査中...' : '🔍 AIで不明を補完'}</button>
       </div>
      </div></div>`;
  }
  const unc = new Set(m._uncertain || []);
  // 表示行: [ラベル, 値, この行に対応するmetaキー（未確認判定用）]
  const rows = [
    ['著者', (m.authors || []).join(', '), ['authors']],
    // 読みは日本語文献のみ。参考文献リストのあいうえお順に使うので未設定なら促す
    ...(isJa ? [['読み', m.author_kana, ['author_kana']]] : []),
    ['出版年', m.year, ['year']], ['誌名 / 収録書名', m.journal, ['journal']],
    ...(m.editor ? [['編者', m.editor, ['editor']]] : []),
    ...(m.series ? [['シリーズ', m.series, ['series']]] : []),
    ['出版地', m.place, ['place']],
    ['出版社', m.publisher, ['publisher']],
    ['巻 / 号', [m.volume, m.issue].filter(Boolean).join(' / '), ['volume', 'issue']],
    ['ページ', m.pages, ['pages']],
    ['種別', (SOURCE_TYPES.find(([t]) => t === m.source_type) || [])[1] || m.source_type, ['source_type']],
    ['言語', a.language, []],
    ['URL', m.url ? `<a href="${safeHref(m.url)}" target="_blank" rel="noopener">${escapeHtml(m.url)}</a>` : null, ['url']],
  ];
  const rowHTML2 = ([k, v, keys]) => {
    let val = k === 'URL' && v ? v : dd(v);
    if (v && keys.some(key => unc.has(key))) {
      val = `<span class="uncertain-val" title="AIの自動補完・未確認の情報です。✏️編集で確定するとこのマークは消えます">${val}<span class="unc-badge">未確認</span></span>`;
    }
    return `<dt>${k}</dt><dd>${val}</dd>`;
  };
  return `<div class="section-block">
    <h4>メタデータ
      <button class="btn-mini" data-action="meta-edit" data-id="${p.id}" title="不明の項目を手動またはAIで補えます">✏️ 編集</button>
    </h4>
    <dl class="meta-table">` + rows.map(rowHTML2).join('') + `</dl></div>`;
}

function fullView(p) {
  const m = p.meta || {}, a = p.analysis || {};
  const kind = a.doc_kind || 'paper';
  let html = metaBlock(p);

  // 非論文（ニュース・ブログ等）: 要点の簡易表示
  if (kind !== 'paper') {
    html += `<span class="kind-chip">${KIND_LABELS[kind] || KIND_LABELS.other}のため簡易表示</span>`;
    if (Array.isArray(a.key_points) && a.key_points.length) {
      html += `<div class="section-block"><h4>要点</h4><div class="section-body">` +
        a.key_points.map(k => `・${escapeHtml(k)}`).join('\n') + `</div></div>`;
    }
    return html;
  }

  // キーワード
  const kws = (a.keywords && a.keywords.length) ? a.keywords : (m.keywords || []);
  if (kws.length) {
    html += `<div class="section-block"><h4>キーワード</h4><div>` +
      kws.map(k => typeof k === 'string'
        ? `<span class="kw-chip">${escapeHtml(k)}</span>`
        : `<span class="kw-chip" title="${escapeHtml([k.proposer, k.year, k.context].filter(Boolean).join(' | '))}">${escapeHtml(k.word || '')}</span>`
      ).join('') + `</div></div>`;
  }

  // 分析セクション
  let hasAnalysis = false;
  for (const [key, label] of SECTION_DEFS) {
    const v = a[key];
    if (!v) continue;
    hasAnalysis = true;
    if (key === 'paragraph_by_paragraph' && Array.isArray(v)) {
      html += `<div class="section-block"><h4>${label}</h4><div class="tbl-wrap"><table class="pbp-table">
        <tr><th>ページ</th><th>主張</th><th>図表</th><th>根拠</th></tr>` +
        v.map(r => `<tr><td>${escapeHtml(r.page_range || '')}</td><td>${escapeHtml(r.thesis || '')}</td>
          <td>${escapeHtml(r.figures || '')}</td><td>${escapeHtml(r.rationale || '')}</td></tr>`).join('') +
        `</table></div></div>`;
    } else {
      html += `<div class="section-block"><h4>${label}</h4>
        <div class="section-body">${escapeHtml(typeof v === 'string' ? v : JSON.stringify(v, null, 1))}</div></div>`;
    }
  }

  if (!hasAnalysis) {
    if (p._analyzing || p.status === 'processing') {
      html += `<div class="skel"></div><div class="skel" style="width:80%"></div><div class="skel" style="width:90%"></div>`;
    } else if (!p._full) {
      html += `<div class="skel"></div><div class="skel" style="width:80%"></div>`;
    } else if (p.has_pdf || m.url) {
      html += `<div class="empty-analysis">9セクション分析はまだありません。<br><br>
        <button class="btn-primary" data-action="analyze" data-id="${p.id}">🔍 詳細分析を生成</button></div>`;
    } else {
      html += `<div class="empty-analysis">9セクション分析はありません（解析元のPDF・URLが未保存の旧データ）。</div>`;
    }
  }
  return html;
}

const CITE_EDIT_FIELDS = [
  ['intext',        '本文中引用（カッコ形式）', ''],
  ['intext_sub',    '本文中引用（地の文）', '「〜によると、…」のように文頭で使う形'],
  ['reference',     '参考文献リスト（標準）', ''],
  ['reference_url', '参考文献リスト（URL版）', 'リンクで参照する場合の表記。空欄でも可'],
];

function citeView(p) {
  const manual = !!((p.meta || {})._citation_manual);
  if (citeEditing) {
    return CITE_EDIT_FIELDS.map(([key, label, hint]) => `
      <div class="cite-label">${label}${hint ? `<span class="cite-note">${hint}</span>` : ''}</div>
      <textarea class="cite-textarea" id="cite-edit-${key}" rows="2">${escapeHtml(p[key] || '')}</textarea>`
    ).join('') + `
      <div class="meta-form-actions" style="margin-top:8px">
        <button class="btn-primary" data-action="cite-save" data-id="${p.id}">保存</button>
        <button class="btn-plain" data-action="cite-cancel">キャンセル</button>
      </div>`;
  }
  let html = `<div style="margin-bottom:8px">
      ${manual ? '<span class="kind-chip">✏️ 手動入力済み</span> ' : ''}
      <button class="btn-mini" data-action="cite-edit" data-id="${p.id}" title="引用文字列を自由に編集できます">✏️ 編集</button>
      ${manual ? `<button class="btn-mini" data-action="cite-reset" data-id="${p.id}" title="編集前のメタデータから自動生成し直します">↺ 自動生成に戻す</button>` : ''}
    </div>
    <div class="cite-label">本文中引用（カッコ形式）</div>
    <div class="cite-box"><span class="cite-text">${escapeHtml(p.intext || '—')}</span>
      <button class="btn-icon" data-action="copy-intext" data-id="${p.id}">📋</button></div>`;
  if (p.intext_sub) {
    html += `
    <div class="cite-label">本文中引用（地の文）<span class="cite-note">「${escapeHtml(p.intext_sub)}によると、…」のように文頭で使う形</span></div>
    <div class="cite-box sub"><span class="cite-text">${escapeHtml(p.intext_sub)}</span>
      <button class="btn-icon" data-action="copy-intext-sub" data-id="${p.id}">📋</button></div>`;
  }
  const m = p.meta || {};
  if (!manual && !(m.authors || []).length && !m.publisher && !m.journal) {
    html += `
    <div class="memo-hint">⚠️ 著者・発行組織が未取得のため参考文献が不完全です（年から始まる表記になります）。
      「フル」タブでメタデータを編集するか、「🔍 AIで不明を補完」をお試しください</div>`;
  }
  html += `
    <div class="cite-label">参考文献リスト（標準）</div>
    <div class="cite-box"><span class="cite-text">${escapeHtml(p.reference || '—')}</span>
      <button class="btn-icon" data-action="copy-ref" data-id="${p.id}">📋</button></div>`;
  if (p.reference_url) {
    html += `
    <div class="cite-label">参考文献リスト（URL版）<span class="cite-note">リンクで参照する場合の表記</span></div>
    <div class="cite-box"><span class="cite-text">${escapeHtml(p.reference_url)}</span>
      <button class="btn-icon" data-action="copy-ref-url" data-id="${p.id}">📋</button></div>`;
  }
  html += `<div class="memo-hint">コピーすると、Word等に貼ったときジャーナル名が自動でイタリックになります</div>`;
  return html;
}

/* ══ SSE ════════════════════════════════════════════════════════════ */
async function readSSE(res) {
  const reader = res.body.getReader();
  const dec = new TextDecoder();
  let buf = '';
  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    buf += dec.decode(value, { stream: true });
    let idx;
    while ((idx = buf.indexOf('\n\n')) >= 0) {
      handleSSE(buf.slice(0, idx));
      buf = buf.slice(idx + 2);
    }
  }
}

function handleSSE(block) {
  let event = 'message', data = '';
  for (const line of block.split('\n')) {
    if (line.startsWith('event: ')) event = line.slice(7).trim();
    else if (line.startsWith('data: ')) data += line.slice(6);
  }
  if (!data) return;
  let d;
  try { d = JSON.parse(data); } catch { return; }

  if (event === 'paper_created') {
    papers.unshift(d);
    renderAll();
    return;
  }
  const p = papers.find(x => x.id === d.id);
  if (!p) return;

  switch (event) {
    case 'pdf':
      p.has_pdf = true;
      break;
    case 'meta':
      p.meta = d.meta; p.intext = d.intext; p.reference = d.reference;
      if (d.tags && d.tags.length) p.tags = d.tags;
      break;
    case 'summary': {
      const { id, tags, ...rest } = d;
      if (tags && tags.length) p.tags = tags;
      p.analysis = { ...p.analysis, ...rest };
      break;
    }
    case 'section':
      p.analysis = { ...p.analysis, [d.section]: d.content };
      break;
    case 'done':
      Object.assign(p, d, { _full: true, _analyzing: false });
      showToast(`✅ 「${(d.meta || {}).title || '文書'}」の解析が完了しました`);
      break;
    case 'error':
      if (d.analyze) {  // 後追い解析の失敗：論文自体はerror扱いにしない
        p._analyzing = false;
        showToast(`❌ 解析失敗: ${d.error}`);
      } else {
        p.status = 'error';
        p._error = d.error;
        showToast(`❌ ${d.error}`);
      }
      break;
  }
  refreshItem(p);
  if (detailId === p.id) { renderDetailHead(p); renderDetailBody(p); }
}

/* ══ アップロード（同時3本までのキュー） ════════════════════════════ */
let activeUploads = 0;
const uploadQueue = [];
const MAX_CONCURRENT = 3;

function enqueueUpload(fd, label) {
  uploadQueue.push([fd, label]);
  pumpUploads();
}
function pumpUploads() {
  while (activeUploads < MAX_CONCURRENT && uploadQueue.length) {
    const [fd, label] = uploadQueue.shift();
    activeUploads++;
    checkAndUpload(fd, label).finally(() => {
      activeUploads--;
      pumpUploads();
    });
  }
  if (uploadQueue.length) setStatus(`⏳ 処理中 ${activeUploads}件 / 順番待ち ${uploadQueue.length}件`);
}

const pendingUploads = new Map();
let duplicateDialogs = Promise.resolve();

function confirmDuplicate(label, matches) {
  // 並行アップロードでも確認ダイアログは一つずつ開く。
  duplicateDialogs = duplicateDialogs.then(() => new Promise(resolve => {
    const dialog = document.getElementById('duplicate-dialog');
    const lines = matches.map(p =>
      `「${p.title}」 ${p.han ? p.han + '班' : '班未設定'}${p.trashed ? '（ゴミ箱内）' : ''}`);
    dialog.querySelector('p').textContent = [label, '', ...lines].join('\n');
    dialog.returnValue = '';
    dialog.onclose = () => resolve(dialog.returnValue === 'add');
    dialog.showModal();
  }));
  return duplicateDialogs;
}

async function checkAndUpload(fd, label) {
  let result;
  try {
    const res = await fetch('/api/upload/duplicates', {
      method: 'POST', body: fd, signal: AbortSignal.timeout(30000),
    });
    if (res.ok) result = await res.json();
  } catch { /* 判定できなくても従来の送信を続ける */ }
  if (!Array.isArray(result?.matches) || !result.key) return uploadStream(fd, label);

  // 同じ入力が先に処理中なら、保存後のタイトル・班で再判定する。
  const { key, matches } = result;
  if (pendingUploads.has(key)) {
    await pendingUploads.get(key);
    return checkAndUpload(fd, label);
  }
  const task = (async () => {
    if (matches.length && !await confirmDuplicate(label, matches)) {
      setStatus('');
      return;
    }
    await uploadStream(fd, label);
  })();
  pendingUploads.set(key, task);
  try {
    await task;
  } finally {
    pendingUploads.delete(key);
  }
}

async function uploadStream(formData, label) {
  setStatus(`⏳ ${label} を送信中...`);
  let res;
  try {
    res = await fetch('/api/upload/stream', {
      method: 'POST', body: formData, headers: { 'X-API-Key': apiKey() },
    });
  } catch (e) {
    setStatus(`❌ 通信エラー: ${e.message}`, true);
    return;
  }
  if (!res.ok) {
    let msg = `HTTP ${res.status}`;
    try { msg = (await res.json()).error || msg; } catch {}
    setStatus(`❌ ${msg}`, true);
    if (res.status === 401) openSettings(msg);
    return;
  }
  setStatus('');
  await readSSE(res);
}

function updateUploadHint() {
  const isPdf = document.querySelector('.utab.active')?.dataset.mode !== 'url';
  document.getElementById('upload-hint').textContent = isPdf
    ? 'PDFはこの枠にドラッグ＆ドロップでもOK。追加先は上で選択中の班'
    : 'arXiv・DOIは書誌情報を直接取得。ニュース・ブログ等は自動判別して簡易解析';
}

function updateUploadGate() {
  // 「すべて」選択中とゴミ箱表示中はアップロード欄ごと非表示（誤投入防止）
  const hidden = trashMode || currentHan === 'all';
  document.getElementById('drop-zone').style.display = hidden ? 'none' : '';
  if (!hidden) updateUploadHint();
  // 手動追加はD班専用（A〜C班は使わないため）
  document.getElementById('tab-manual').hidden = (currentHan !== 'D');
}

function requireUploadHan() {
  if (!apiKey()) { openSettings('APIキーを設定するとアップロードできます'); return null; }
  if (currentHan === 'all') {
    showToast('左上の班フィルターで追加先の班（A〜D）を選択してください');
    return null;
  }
  return currentHan;
}

function uploadPdfFiles(files) {
  const han = requireUploadHan();
  if (!han) return;
  for (const file of files) {
    if (!file.name.toLowerCase().endsWith('.pdf')) { showToast(`${file.name} はPDFではありません`); continue; }
    const fd = new FormData();
    fd.append('pdf', file);
    fd.append('han', han);
    fd.append('mode', analysisMode);
    enqueueUpload(fd, file.name);
  }
}

function uploadUrl() {
  const han = requireUploadHan();
  if (!han) return;
  const input = document.getElementById('url-input');
  const url = input.value.trim();
  if (!url) { input.focus(); return; }
  const fd = new FormData();
  fd.append('url', url);
  fd.append('han', han);
  fd.append('mode', analysisMode);
  enqueueUpload(fd, url);
  input.value = '';
}

/* 後追いフル解析 */
async function runAnalyze(id) {
  if (!apiKey()) { openSettings('APIキーを設定すると解析できます'); return; }
  const p = findPaper(id);
  if (!p || p._analyzing) return;
  p._analyzing = true;
  refreshItem(p);
  if (detailId === id) { renderDetailHead(p); renderDetailBody(p, true); }
  try {
    const res = await fetch(`/api/papers/${id}/analyze/stream`, {
      method: 'POST', headers: { 'X-API-Key': apiKey() },
    });
    if (!res.ok) {
      let msg = `HTTP ${res.status}`;
      try { msg = (await res.json()).error || msg; } catch {}
      showToast(`❌ ${msg}`);
      if (res.status === 401) openSettings(msg);
      return;
    }
    await readSSE(res);
  } finally {
    p._analyzing = false;
    refreshItem(p);
    if (detailId === id) { renderDetailHead(p); renderDetailBody(p); }
  }
}

/* 不明メタデータのAI補完（Google検索グラウンディング） */
async function runEnrich(id) {
  if (!apiKey()) { openSettings('APIキーを設定すると補完できます'); return; }
  const p = findPaper(id);
  if (!p || p._enriching) return;
  p._enriching = true;
  if (detailId === id) renderDetailBody(p, true);
  try {
    const res = await fetch(`/api/papers/${id}/enrich`, {
      method: 'POST', headers: { 'X-API-Key': apiKey() },
    });
    const d = await res.json();
    if (!res.ok) {
      showToast(`❌ ${d.error || 'HTTP ' + res.status}`);
      if (res.status === 401) openSettings(d.error);
      return;
    }
    Object.assign(p, d.paper, { _full: true, _enriching: false });
    if (d.filled.length) {
      const note = d.uncertain.length ? `（${d.uncertain.length}項目は要確認マーク付き）` : '';
      showToast(`✅ ${d.filled.length}項目を補完しました${note}`);
    } else {
      showToast('検索しましたが、補完できる確かな情報は見つかりませんでした');
    }
  } catch (e) {
    showToast(`❌ 通信エラー: ${e.message}`);
  } finally {
    p._enriching = false;
    refreshItem(p);
    if (detailId === id) { renderDetailHead(p); renderDetailBody(p, true); }
  }
}

/* ══ アクション ═════════════════════════════════════════════════════ */
/* 引用のリッチコピー: HTML版（*〜*→イタリック）とプレーン版（アスタリスク除去）を
   同時にクリップボードへ。Word/Googleドキュメントに貼ると本物のイタリックになる */
// 1行＝1文献。Wordに貼ったとき文献ごとに独立した段落になるよう <div> で包む
// （<br> だと1つの段落の中の折り返し扱いになり、ぶら下げインデント等がかけられない）
function citationToHtml(text) {
  return text.split('\n')
    .map(line => `<div>${escapeHtml(line).replace(/\*([^*]+)\*/g, '<i>$1</i>') || '<br>'}</div>`)
    .join('');
}
function citationToPlain(text) {
  return text.replace(/\*([^*]+)\*/g, '$1');
}
async function copyCitation(text, btn, toastMsg) {
  const plain = citationToPlain(text);
  try {
    if (window.ClipboardItem) {
      await navigator.clipboard.write([new ClipboardItem({
        'text/html': new Blob([citationToHtml(text)], { type: 'text/html' }),
        'text/plain': new Blob([plain], { type: 'text/plain' }),
      })]);
    } else {
      await navigator.clipboard.writeText(plain);
    }
  } catch {
    try { await navigator.clipboard.writeText(plain); } catch { return; }
  }
  if (btn) {
    const orig = btn.textContent;
    btn.classList.add('copied');
    btn.textContent = '✅';
    setTimeout(() => { btn.classList.remove('copied'); btn.textContent = orig; }, 1500);
  }
  if (toastMsg) showToast(toastMsg);
}

function copyToClipboard(text, btn, toastMsg) {
  navigator.clipboard.writeText(text).then(() => {
    if (btn) {
      const orig = btn.textContent;
      btn.classList.add('copied');
      btn.textContent = '✅';
      setTimeout(() => { btn.classList.remove('copied'); btn.textContent = orig; }, 1500);
    }
    if (toastMsg) showToast(toastMsg);
  });
}

async function patchPaper(id, body) {
  const res = await fetch(`/api/papers/${id}`, {
    method: 'PATCH', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  });
  return res.json();
}

async function saveMemoField(id, field, value, notify = false) {
  const p = findPaper(id);
  if (field === 'memo') {
    await patchPaper(id, { memo: value });
    if (p) p.memo = value;
  } else {
    await patchPaper(id, { notes: { [field]: value } });
    if (p) p.notes = { ...p.notes, [field]: value };
  }
  if (notify) showToast('メモを保存しました');
}

async function saveTags(id, raw) {
  const tags = raw.split(/[,、]/).map(s => s.trim()).filter(Boolean).slice(0, 2);
  const updated = await patchPaper(id, { tags });
  const p = findPaper(id);
  if (p) p.tags = updated.tags;
  refreshItem(p);
  if (detailId === id) renderDetailHead(p);
}

async function saveMarker(id, color) {
  const updated = await patchPaper(id, { marker: color });
  const p = findPaper(id);
  if (p) p.marker = updated.marker || '';
  refreshItem(p);
}

/* マーカーのパレットをボタン近傍にポップ表示（プリセット6色＋クリア） */
function openMarkerPalette(btn, id) {
  document.querySelector('.marker-pop')?.remove();
  const p = findPaper(id);
  const pop = document.createElement('div');
  pop.className = 'marker-pop';
  pop.innerHTML = MARKERS.map(c =>
    `<button class="marker-swatch ${p && p.marker === c ? 'sel' : ''}" data-c="${c}"
      style="--mk:${c}" title="${c}"></button>`).join('') +
    `<button class="marker-swatch clear" data-c="" title="クリア">✕</button>`;
  document.body.appendChild(pop);
  const r = btn.getBoundingClientRect();
  pop.style.top = `${window.scrollY + r.bottom + 4}px`;
  pop.style.left = `${window.scrollX + Math.min(r.left, window.innerWidth - pop.offsetWidth - 8)}px`;
  const close = () => { pop.remove(); document.removeEventListener('click', onDoc, true); };
  const onDoc = (e) => {
    const sw = e.target.closest('.marker-swatch');
    if (sw && pop.contains(sw)) { e.preventDefault(); saveMarker(id, sw.dataset.c); close(); return; }
    if (!pop.contains(e.target)) close();
  };
  setTimeout(() => document.addEventListener('click', onDoc, true), 0);
}

/* 事実(memo)の文章をダブルクリックすると開く、根拠原文の貼り付けポップアップ
   （notes.quote に保存。専用の常時表示欄は作らず、必要な時だけ描く） */
function openQuotePopover(anchorEl, id) {
  document.querySelector('.quote-pop')?.remove();
  const p = findPaper(id);
  const cur = ((p && p.notes) || {}).quote || '';
  const pop = document.createElement('div');
  pop.className = 'quote-pop';
  pop.innerHTML = `
    <div class="cite-label">根拠となる原文（論文本文からの引用）</div>
    <textarea class="cite-textarea" id="quote-pop-text" rows="4"
      placeholder="論文本文から該当箇所を貼り付け">${escapeHtml(cur)}</textarea>
    <div class="meta-form-actions">
      <button class="btn-primary" id="quote-pop-save">保存</button>
      <button class="btn-plain" id="quote-pop-close">閉じる</button>
    </div>`;
  document.body.appendChild(pop);
  const r = anchorEl.getBoundingClientRect();
  pop.style.top = `${window.scrollY + r.bottom + 4}px`;
  pop.style.left = `${window.scrollX + Math.min(r.left, window.innerWidth - pop.offsetWidth - 12)}px`;
  const ta = document.getElementById('quote-pop-text');
  ta.focus();
  const close = () => { pop.remove(); document.removeEventListener('click', onDoc, true); };
  const onDoc = (e) => { if (!pop.contains(e.target)) close(); };
  setTimeout(() => document.addEventListener('click', onDoc, true), 0);
  document.getElementById('quote-pop-save').addEventListener('click', async () => {
    await saveMemoField(id, 'quote', ta.value);
    close();
    const p2 = findPaper(id);
    if (detailId === id && p2) renderDetailBody(p2, true);
  });
  document.getElementById('quote-pop-close').addEventListener('click', close);
}

async function saveMetaEdits(id) {
  const meta = {};
  document.querySelectorAll('#detail-body [data-meta-key]').forEach(inp => {
    const k = inp.dataset.metaKey;
    const v = inp.value.trim();
    meta[k] = k === 'authors'
      ? v.split(/[,、・]/).map(s => s.trim()).filter(Boolean)
      : (v || null);
  });
  const updated = await patchPaper(id, { meta });
  const p = findPaper(id);
  if (p) Object.assign(p, { meta: updated.meta, intext: updated.intext, reference: updated.reference });
  metaEditing = false;
  refreshItem(p);
  if (detailId === id) { renderDetailHead(p); renderDetailBody(p, true); }
  showToast('メタデータを更新しました（引用も再生成）');
}

async function saveCiteEdits(id) {
  const body = {};
  for (const [key] of CITE_EDIT_FIELDS) {
    const el = document.getElementById(`cite-edit-${key}`);
    if (el) body[key] = el.value;
  }
  const updated = await patchPaper(id, body);
  const p = findPaper(id);
  if (p) Object.assign(p, {
    intext: updated.intext, intext_sub: updated.intext_sub,
    reference: updated.reference, reference_url: updated.reference_url, meta: updated.meta,
  });
  citeEditing = false;
  refreshItem(p);
  if (detailId === id) renderDetailBody(p, true);
  showToast('参考文献を保存しました');
}

async function resetCiteEdits(id) {
  if (!confirm('手動編集を破棄し、メタデータから自動生成し直しますか？')) return;
  const updated = await patchPaper(id, { resetCitations: true });
  const p = findPaper(id);
  if (p) Object.assign(p, {
    intext: updated.intext, intext_sub: updated.intext_sub,
    reference: updated.reference, reference_url: updated.reference_url, meta: updated.meta,
  });
  refreshItem(p);
  if (detailId === id) renderDetailBody(p, true);
  showToast('自動生成に戻しました');
}

async function trashPaper(id) {
  await patchPaper(id, { trashed: true });
  const p = papers.find(x => x.id === id);
  papers = papers.filter(x => x.id !== id);
  if (p) trashPapers.unshift(p);
  if (detailId === id) closeDetail();
  renderAll();
  showToast('🗑 ゴミ箱に移動しました（ゴミ箱ボタンから復元できます）');
}

async function restorePaper(id) {
  await patchPaper(id, { trashed: false });
  const p = trashPapers.find(x => x.id === id);
  trashPapers = trashPapers.filter(x => x.id !== id);
  if (p) papers.unshift(p);
  if (detailId === id) closeDetail();
  renderAll();
  showToast('♻️ 復元しました');
}

async function purgePaper(id) {
  const p = findPaper(id);
  if (!confirm(`「${(p?.meta || {}).title || 'この論文'}」を完全に削除しますか？\nPDF・分析・メモもすべて消えます。元に戻せません。`)) return;
  await fetch(`/api/papers/${id}`, { method: 'DELETE' });
  trashPapers = trashPapers.filter(x => x.id !== id);
  if (detailId === id) closeDetail();
  renderAll();
  showToast('完全に削除しました');
}

/* 参考文献一括コピー（表示中・日本語→英語・著者表記順・空行区切り）
   組み立てロジックは static/reflist.js（同一著者同年の a/b 添字もそこで付く）
   langFilter: 'all' | 'ja'（日本語のみ） | 'en'（英語のみ） */
const isJaPaper = p => (p.analysis || {}).language === 'ja'
  || /[぀-ヿ一-鿿]/.test(((p.meta || {}).authors || []).join('') + (p.reference || ''));

function exportReferences(langFilter = 'all') {
  const items = visiblePapers().filter(p => p.reference).map(p => ({
    reference: p.reference,
    ja: isJaPaper(p),
    reading: (p.meta || {}).author_kana || '',  // 日本語のあいうえお順に使う
  }));
  const { text, count, missingReading } = RefList.build(items, langFilter);
  if (count === 0) { showToast('コピーする文献がありません'); return; }
  const label = { all: '・日本語→英語', ja: '・日本語のみ', en: '・英語のみ' }[langFilter];
  const warn = missingReading
    ? `／⚠️ ${missingReading}件は読み未設定のため並び順が不正確です`
    : '';
  copyCitation(text, null,
    `参考文献リスト ${count}件をコピーしました（著者名順${label}）${warn}`);
}

/* ══ 設定モーダル ═══════════════════════════════════════════════════ */
function openSettings(message) {
  const modal = document.getElementById('settings-modal');
  document.getElementById('api-key-input').value = apiKey();
  const st = document.getElementById('key-status');
  st.textContent = message || '';
  st.className = message ? 'ng' : '';
  modal.hidden = false;
}
function closeSettings() { document.getElementById('settings-modal').hidden = true; }

async function saveAndTestKey() {
  const input = document.getElementById('api-key-input');
  const st = document.getElementById('key-status');
  const key = input.value.trim();
  if (!key) { st.textContent = 'キーを入力してください'; st.className = 'ng'; return; }
  localStorage.setItem('gemini_api_key', key);
  st.textContent = '接続確認中...';
  st.className = '';
  try {
    const res = await fetch('/api/test-key', { method: 'POST', headers: { 'X-API-Key': key } });
    const d = await res.json();
    if (res.ok && d.ok) {
      st.textContent = '✅ 接続OK！（この端末に保存されました。次回の入力は不要です）';
      st.className = 'ok';
      setTimeout(closeSettings, 1300);
    } else {
      st.textContent = `❌ ${d.error || '接続できませんでした'}`;
      st.className = 'ng';
    }
  } catch (e) {
    st.textContent = `❌ 通信エラー: ${e.message}`;
    st.className = 'ng';
  }
}

/* ══ 手動追加モーダル（D班専用） ═══════════════════════════════════════ */
function openManualModal() {
  if (currentHan !== 'D') { showToast('手動追加はD班のみ利用できます'); return; }
  document.querySelectorAll('#manual-modal input').forEach(inp => inp.value = '');
  document.getElementById('manual-source-type').value = 'book';
  document.getElementById('manual-status').textContent = '';
  document.getElementById('manual-modal').hidden = false;
  document.getElementById('manual-title').focus();
}
function closeManualModal() { document.getElementById('manual-modal').hidden = true; }

async function submitManualPaper() {
  const title = document.getElementById('manual-title').value.trim();
  if (!title) { showToast('タイトルは必須です'); document.getElementById('manual-title').focus(); return; }
  const authors = document.getElementById('manual-authors').value
    .split(/[,、]/).map(s => s.trim()).filter(Boolean);
  const body = {
    han: 'D',
    title,
    authors,
    author_kana: document.getElementById('manual-author-kana').value.trim(),
    year: document.getElementById('manual-year').value.trim(),
    place: document.getElementById('manual-place').value.trim(),
    source_type: document.getElementById('manual-source-type').value,
    journal: document.getElementById('manual-journal').value.trim(),
    editor: document.getElementById('manual-editor').value.trim(),
    series: document.getElementById('manual-series').value.trim(),
    publisher: document.getElementById('manual-publisher').value.trim(),
    volume: document.getElementById('manual-volume').value.trim(),
    issue: document.getElementById('manual-issue').value.trim(),
    pages: document.getElementById('manual-pages').value.trim(),
    url: document.getElementById('manual-url').value.trim(),
  };
  const st = document.getElementById('manual-status');
  st.textContent = '⏳ 追加中...';
  try {
    const res = await fetch('/api/papers/manual', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    });
    const d = await res.json();
    if (!res.ok) { st.textContent = `❌ ${d.error || '追加できませんでした'}`; return; }
    papers.unshift(d);
    closeManualModal();
    renderAll();
    localStorage.setItem('card_view', 'cite');
    openDetail(d.id);
    showToast('参考文献を追加しました。「引用」タブから自由に編集できます');
  } catch (e) {
    st.textContent = `❌ 通信エラー: ${e.message}`;
  }
}

/* ══ イベント配線 ═══════════════════════════════════════════════════ */
function handleActionClick(e) {
  const opener = e.target.closest('[data-open]');
  if (opener) { openDetail(opener.dataset.open); return; }

  const btn = e.target.closest('[data-action]');
  if (!btn) return;
  const id = btn.dataset.id;
  const p = id && findPaper(id);
  switch (btn.dataset.action) {
    case 'copy-intext':  p && copyCitation(p.intext || '', btn, p.intext); break;
    case 'copy-intext-sub': p && copyCitation(p.intext_sub || '', btn, `${p.intext_sub}（地の文形式）をコピーしました`); break;
    case 'copy-ref':     p && copyCitation(p.reference || '', btn, '参考文献（標準）をコピーしました'); break;
    case 'copy-ref-url': p && copyCitation(p.reference_url || '', btn, '参考文献（URL版）をコピーしました'); break;
    case 'marker':       btn && id && openMarkerPalette(btn, id); break;
    case 'copy-summary': p && copyToClipboard((p.analysis || {}).simple_summary || (p.meta || {}).summary_ja || '', btn, '要約をコピーしました'); break;
    case 'trash':        trashPaper(id); break;
    case 'restore':      restorePaper(id); break;
    case 'purge':        purgePaper(id); break;
    case 'analyze':      runAnalyze(id); break;
    case 'enrich':       runEnrich(id || detailId); break;
    case 'meta-edit': {  // data-id を持たないので detailId を使う
      metaEditing = true;
      const dp = findPaper(detailId);
      if (dp) renderDetailBody(dp, true);
      break;
    }
    case 'meta-cancel': {
      metaEditing = false;
      const dp = findPaper(detailId);
      if (dp) renderDetailBody(dp, true);
      break;
    }
    case 'meta-save':    saveMetaEdits(id || detailId); break;
    case 'cite-edit': {
      citeEditing = true;
      const dp = findPaper(detailId);
      if (dp) renderDetailBody(dp, true);
      break;
    }
    case 'cite-cancel': {
      citeEditing = false;
      const dp = findPaper(detailId);
      if (dp) renderDetailBody(dp, true);
      break;
    }
    case 'cite-save':    saveCiteEdits(id || detailId); break;
    case 'cite-reset':   resetCiteEdits(id || detailId); break;
    case 'quote-open':   btn && id && openQuotePopover(btn, id); break;
    case 'link-add-open': btn && id && openLinkAddPopover(btn, id); break;
    case 'link-remove':  btn && id && btn.dataset.target && removeLink(id, btn.dataset.target); break;
    case 'edit-tags': {
      const holder = document.getElementById('detail-tags');
      const cur = (findPaper(detailId)?.tags || []).join(', ');
      holder.innerHTML = `<input id="tags-input" value="${escapeHtml(cur)}"
        placeholder="タグ2つまで（カンマ区切り）">`;
      const inp = document.getElementById('tags-input');
      inp.focus();
      const commit = () => saveTags(detailId, inp.value);
      inp.addEventListener('keydown', ev => { if (ev.key === 'Enter') commit(); });
      inp.addEventListener('blur', commit);
      break;
    }
  }
}
cardsEl.addEventListener('click', handleActionClick);

const detailModal = document.getElementById('detail-modal');
detailModal.addEventListener('click', e => {
  if (e.target === detailModal) { closeDetail(); return; }
  if (e.target.closest('#detail-close')) { closeDetail(); return; }
  const tab = e.target.closest('#detail-tabs .ctab');
  if (tab) {
    localStorage.setItem('card_view', tab.dataset.tab);
    const p = findPaper(detailId);
    if (p) { renderDetailTabs(); renderDetailBody(p, true); }
    return;
  }
  handleActionClick(e);
});

detailModal.addEventListener('change', async e => {
  if (e.target.id === 'detail-han' && detailId) {
    const updated = await patchPaper(detailId, { han: e.target.value });
    const p = findPaper(detailId);
    if (p) Object.assign(p, { han: updated.han, intext: updated.intext, reference: updated.reference });
    refreshItem(p);
    showToast(`${updated.han}班に変更しました`);
  }
});
const memoDebounce = {};
detailModal.addEventListener('input', e => {
  if (!e.target.classList.contains('memo')) return;
  const { id, field } = e.target.dataset;
  const k = `${id}:${field}`;
  (memoDebounce[k] ||= debounce(v => saveMemoField(id, field, v), 800))(e.target.value);
});
detailModal.addEventListener('keydown', e => {
  if (e.target.classList.contains('memo') && e.key === 'Enter' && (e.ctrlKey || e.metaKey)) {
    e.preventDefault();
    saveMemoField(e.target.dataset.id, e.target.dataset.field, e.target.value, true);
  }
});
// 事実(memo)の文章を選択してダブルクリック→根拠となる論文本文を貼り付けるポップアップを開く
detailModal.addEventListener('dblclick', e => {
  const ta = e.target.closest('textarea[data-quote-trigger]');
  if (ta) openQuotePopover(ta, ta.dataset.id);
});

document.addEventListener('keydown', e => {
  if (e.key === 'Escape') {
    if (!detailModal.hidden) closeDetail();
    else if (!document.getElementById('manual-modal').hidden) closeManualModal();
    else closeSettings();
  }
});

// 班フィルター（＝アップロード先）
document.getElementById('filters').addEventListener('click', e => {
  const btn = e.target.closest('.filter-btn');
  if (!btn) return;
  document.querySelectorAll('.filter-btn').forEach(b => b.classList.remove('active'));
  btn.classList.add('active');
  currentHan = btn.dataset.han;
  renderAll();
});

// 検索・ソート・ビュー切替
document.getElementById('search').addEventListener('input',
  debounce(e => { searchQuery = e.target.value.trim(); renderAll(); }, 150));
document.getElementById('sort-select').addEventListener('change', e => {
  sortKey = e.target.value;
  localStorage.setItem('sort_key', sortKey);
  renderAll();
});
document.getElementById('view-toggle').addEventListener('click', e => {
  const btn = e.target.closest('[data-view]');
  if (!btn) return;
  viewMode = btn.dataset.view;
  localStorage.setItem('view_mode', viewMode);
  updateViewToggle();
  renderAll();
});
function updateViewToggle() {
  document.querySelectorAll('#view-toggle [data-view]').forEach(b =>
    b.classList.toggle('active', b.dataset.view === viewMode));
}

// 解析モード（フル/ライト）
document.getElementById('mode-toggle').addEventListener('click', e => {
  const btn = e.target.closest('[data-analysis-mode]');
  if (!btn) return;
  analysisMode = btn.dataset.analysisMode;
  localStorage.setItem('analysis_mode', analysisMode);
  updateModeToggle();
});
function updateModeToggle() {
  document.querySelectorAll('#mode-toggle [data-analysis-mode]').forEach(b =>
    b.classList.toggle('active', b.dataset.analysisMode === analysisMode));
}

// ゴミ箱切替
document.getElementById('btn-trash').addEventListener('click', async () => {
  trashMode = !trashMode;
  if (trashMode) await loadTrash();
  renderAll();
});

// アップロードタブ（PDF/URL/手動）
document.querySelectorAll('.utab').forEach(tab => {
  tab.addEventListener('click', () => {
    if (tab.dataset.mode === 'manual') { openManualModal(); return; }
    document.querySelectorAll('.utab').forEach(t => t.classList.remove('active'));
    tab.classList.add('active');
    const isPdf = tab.dataset.mode === 'pdf';
    document.getElementById('pane-pdf').hidden = !isPdf;
    document.getElementById('pane-url').hidden = isPdf;
    updateUploadHint();
  });
});
document.getElementById('btn-manual-save').addEventListener('click', submitManualPaper);
document.getElementById('btn-manual-close').addEventListener('click', closeManualModal);
document.getElementById('manual-modal').addEventListener('click', e => {
  if (e.target.id === 'manual-modal') closeManualModal();
});

// PDF選択・ドラッグ＆ドロップ
document.getElementById('btn-pick').addEventListener('click',
  () => document.getElementById('pdf-input').click());
document.getElementById('pdf-input').addEventListener('change', e => {
  if (e.target.files.length) uploadPdfFiles(e.target.files);
  e.target.value = '';
});
const dropZone = document.getElementById('drop-zone');
dropZone.addEventListener('dragover', e => {
  e.preventDefault();
  if (currentHan !== 'all') dropZone.classList.add('drag');
});
dropZone.addEventListener('dragleave', () => dropZone.classList.remove('drag'));
dropZone.addEventListener('drop', e => {
  e.preventDefault();
  dropZone.classList.remove('drag');
  if (currentHan === 'all') { showToast('左上の班フィルターで追加先の班（A〜D）を選択してください'); return; }
  if (e.dataTransfer.files.length) uploadPdfFiles(e.dataTransfer.files);
});

// URL追加
document.getElementById('btn-url').addEventListener('click', uploadUrl);
document.getElementById('url-input').addEventListener('keydown', e => {
  if (e.key === 'Enter') { e.preventDefault(); uploadUrl(); }
});

// ヘッダー
// 参考文献コピー: メニューで すべて/日本語のみ/英語のみ を選択
document.getElementById('btn-export').addEventListener('click', e => {
  e.stopPropagation();
  const menu = document.getElementById('export-menu');
  menu.hidden = !menu.hidden;
});
document.getElementById('export-menu').addEventListener('click', e => {
  const btn = e.target.closest('[data-export]');
  if (!btn) return;
  document.getElementById('export-menu').hidden = true;
  exportReferences(btn.dataset.export);
});
document.addEventListener('click', e => {
  const menu = document.getElementById('export-menu');
  if (!menu.hidden && !e.target.closest('.export-wrap')) menu.hidden = true;
});
document.getElementById('btn-settings').addEventListener('click', () => openSettings());

// 設定モーダル
document.getElementById('btn-key-save').addEventListener('click', saveAndTestKey);
document.getElementById('btn-modal-close').addEventListener('click', closeSettings);
document.getElementById('btn-key-toggle').addEventListener('click', () => {
  const inp = document.getElementById('api-key-input');
  inp.type = inp.type === 'password' ? 'text' : 'password';
});
document.getElementById('settings-modal').addEventListener('click', e => {
  if (e.target.id === 'settings-modal') closeSettings();
});
document.getElementById('api-key-input').addEventListener('keydown', e => {
  if (e.key === 'Enter') saveAndTestKey();
});

/* ══ 起動 ═══════════════════════════════════════════════════════════ */
document.querySelector(`.filter-btn[data-han="${currentHan}"]`).classList.add('active');
document.getElementById('sort-select').value = sortKey;
updateViewToggle();
updateModeToggle();
loadPapers().then(() => {
  if (!apiKey()) openSettings();
});
// 班デザインが変わったら再描画（班名・色・バナーを反映）
if (window.Teams) window.Teams.onChange(() => renderAll());
