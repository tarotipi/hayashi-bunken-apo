'use strict';

/* ══ 状態 ═══════════════════════════════════════════════════════════ */
let papers = [];        // 通常一覧（軽量: analysisはtheme_oneword/languageのみ。詳細取得で拡充）
let trashPapers = [];   // ゴミ箱一覧
let trashMode = false;
let currentHan = 'all';
let searchQuery = '';
let sortKey = localStorage.getItem('sort_key') || 'added_desc';
let viewMode = localStorage.getItem('view_mode') || 'list';
let hanOverride = localStorage.getItem('last_han') || 'A';  // アップロード先の班
let detailId = null;    // 開いている詳細モーダルの論文id

const cardsEl  = document.getElementById('cards');
const statusEl = document.getElementById('upload-status');
const HANS = ['A', 'B', 'C', 'D'];

/* ══ ユーティリティ ═════════════════════════════════════════════════ */
function escapeHtml(s) {
  return String(s ?? '').replace(/[&<>"']/g,
    c => ({ '&':'&amp;', '<':'&lt;', '>':'&gt;', '"':'&quot;', "'":'&#39;' }[c]));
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
const SORTS = {
  added_desc: (a, b) => (b.added_at || '').localeCompare(a.added_at || ''),
  added_asc:  (a, b) => (a.added_at || '').localeCompare(b.added_at || ''),
  year_desc:  (a, b) => (b.meta.year || '0').localeCompare(a.meta.year || '0'),
  year_asc:   (a, b) => (a.meta.year || '9999').localeCompare(b.meta.year || '9999'),
  author_asc: (a, b) => firstAuthor(a).localeCompare(firstAuthor(b)),
  title_asc:  (a, b) => (a.meta.title || '').toLowerCase().localeCompare((b.meta.title || '').toLowerCase()),
};
const firstAuthor = p => ((p.meta.authors || [])[0] || 'zzz').toLowerCase();

function visiblePapers() {
  const src = trashMode ? trashPapers : papers;
  const q = searchQuery.toLowerCase();
  const list = src.filter(p => {
    if (currentHan !== 'all' && p.han !== currentHan) return false;
    if (!q) return true;
    const m = p.meta || {}, a = p.analysis || {};
    const hay = [m.title, (m.authors || []).join(' '), (m.keywords || []).join(' '),
                 a.theme_oneword, p.memo, Object.values(p.notes || {}).join(' ')]
      .join(' ').toLowerCase();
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

  document.getElementById('drop-zone').style.display = trashMode ? 'none' : '';
  document.getElementById('btn-trash').classList.toggle('active', trashMode);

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
  const label = (p.analysis || {}).theme_oneword || (p.meta.title || '📄').slice(0, 12);
  return `<div class="${cls} ph han-bg-${escapeHtml(p.han)}" data-open="${p.id}">${escapeHtml(label)}</div>`;
}

function statusChip(p) {
  if (p.status === 'processing') return '<span class="processing-chip">解析中</span>';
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
    <button class="btn-icon" data-action="copy-intext" data-id="${p.id}" title="本文中引用をコピー">📋 引用</button>
    <button class="btn-icon" data-action="copy-ref" data-id="${p.id}" title="参考文献をコピー">📑 文献</button>
    <button class="btn-icon danger" data-action="trash" data-id="${p.id}" title="ゴミ箱へ移動">🗑</button>`;
}

function rowHTML(p) {
  const m = p.meta || {};
  const authors = (m.authors || []).slice(0, 3).join(', ') + ((m.authors || []).length > 3 ? ', et al.' : '');
  const sub = [authors, m.journal, m.year ? `(${m.year})` : ''].filter(Boolean).join(' · ');
  return `
<div class="row ${p.status === 'error' ? 'error' : ''}" id="item-${p.id}">
  ${thumbHTML(p, 'row-thumb')}
  <div class="row-main">
    <div class="row-title" data-open="${p.id}">${m.title ? hl(m.title) : (p.status === 'processing' ? '解析中...' : 'タイトル不明')}</div>
    <div class="row-sub">${hl(sub)}</div>
  </div>
  <span class="han-badge han-${escapeHtml(p.han)}">${escapeHtml(p.han || '?')}</span>
  ${statusChip(p)}
  <div class="row-actions">${actionsHTML(p)}</div>
</div>`;
}

function tileHTML(p) {
  const m = p.meta || {}, a = p.analysis || {};
  return `
<div class="tile ${p.status === 'error' ? 'error' : ''}" id="item-${p.id}">
  ${thumbHTML(p, 'tile-thumb')}
  <div class="tile-body">
    <div class="tile-top">
      <span class="han-badge han-${escapeHtml(p.han)}">${escapeHtml(p.han || '?')}</span>
      <span class="tile-year">${escapeHtml(m.year || '')}</span>
      ${statusChip(p)}
    </div>
    <div class="tile-title" data-open="${p.id}">${m.title ? hl(m.title) : (p.status === 'processing' ? '解析中...' : 'タイトル不明')}</div>
    ${a.theme_oneword ? `<span class="theme-chip">${hl(a.theme_oneword)}</span>` : ''}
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
const currentTab = () => localStorage.getItem('card_view') || 'summary';

async function openDetail(id) {
  detailId = id;
  const modal = document.getElementById('detail-modal');
  modal.hidden = false;
  renderDetail();  // 手元のデータで即表示
  const p = findPaper(id);
  if (p && !p._full && p.status !== 'processing') {
    try { await fetchFull(id); renderDetail(); }
    catch (e) { showToast(`❌ ${e.message}`); }
  }
}
function closeDetail() {
  detailId = null;
  document.getElementById('detail-modal').hidden = true;
}

function renderDetail() {
  const p = detailId && findPaper(detailId);
  if (!p) { closeDetail(); return; }
  renderDetailHead(p);
  renderDetailTabs();
  renderDetailBody(p);
  renderDetailMemos(p);
}

function renderDetailHead(p) {
  const m = p.meta || {};
  const authors = (m.authors || []).join(', ');
  const sub = [authors, m.journal, m.year ? `(${m.year})` : ''].filter(Boolean).join(' · ');
  document.getElementById('detail-head').innerHTML = `
    <div class="detail-toprow">
      <select class="han-select-sm" id="detail-han">
        ${HANS.map(h => `<option value="${h}" ${p.han === h ? 'selected' : ''}>${h}班</option>`).join('')}
      </select>
      ${statusChip(p)}
      ${p.has_pdf ? `<a class="btn-pdf" href="/api/papers/${p.id}/pdf">⬇ 元PDF</a>` : ''}
      ${trashMode
        ? `<button class="btn-icon" data-action="restore" data-id="${p.id}">♻️ 復元</button>`
        : `<button class="btn-icon danger" data-action="trash" data-id="${p.id}">🗑 ゴミ箱へ</button>`}
      <button class="detail-close" id="detail-close" title="閉じる">✕</button>
    </div>
    <div class="detail-title">${escapeHtml(m.title || 'タイトル不明')}</div>
    <div class="detail-sub">${escapeHtml(sub)}</div>
    ${p._error ? `<div class="error-banner">❌ ${escapeHtml(p._error)}</div>` : ''}`;
}

function renderDetailTabs() {
  document.querySelectorAll('#detail-tabs .ctab').forEach(b =>
    b.classList.toggle('active', b.dataset.tab === currentTab()));
}

function renderDetailBody(p) {
  const tab = currentTab();
  const body = document.getElementById('detail-body');
  body.innerHTML = tab === 'summary' ? summaryView(p) : tab === 'full' ? fullView(p) : citeView(p);
}

function summaryView(p) {
  const m = p.meta || {}, a = p.analysis || {};
  if (p.status === 'processing' && !a.simple_summary && !m.summary_ja) {
    return `<div class="skel" style="width:30%"></div><div class="skel"></div><div class="skel" style="width:85%"></div>`;
  }
  if (!p._full && !a.simple_summary && p.status !== 'processing') {
    return `<div class="skel"></div><div class="skel" style="width:80%"></div>`;
  }
  const summary = a.simple_summary || m.summary_ja || '要約なし';
  return `
    ${a.theme_oneword ? `<span class="theme-chip">${escapeHtml(a.theme_oneword)}</span>` : ''}
    <div class="summary">${escapeHtml(summary)}</div>
    <div style="margin-top:8px">
      <button class="btn-icon" data-action="copy-summary" data-id="${p.id}">📋 要約をコピー</button>
    </div>`;
}

const UNKNOWN = '<span class="unknown">不明</span>';
const dd = v => v ? escapeHtml(String(v)) : UNKNOWN;

function fullView(p) {
  const m = p.meta || {}, a = p.analysis || {};
  let html = '';

  // 0. メタデータ（欠落項目は「不明」と明記）
  const rows = [
    ['著者', (m.authors || []).join(', ')],
    ['出版年', m.year], ['誌名', m.journal], ['出版社', m.publisher],
    ['巻 / 号', [m.volume, m.issue].filter(Boolean).join(' / ')],
    ['ページ', m.pages], ['DOI', m.doi], ['種別', m.source_type], ['言語', a.language],
    ['URL', m.url ? `<a href="${escapeHtml(m.url)}" target="_blank" rel="noopener">${escapeHtml(m.url)}</a>` : null],
  ];
  html += `<div class="section-block"><h4>メタデータ</h4><dl class="meta-table">` +
    rows.map(([k, v]) => `<dt>${k}</dt><dd>${k === 'URL' && v ? v : dd(v)}</dd>`).join('') +
    `</dl></div>`;

  // 1. キーワード
  const kws = (a.keywords && a.keywords.length) ? a.keywords : (m.keywords || []);
  if (kws.length) {
    html += `<div class="section-block"><h4>キーワード</h4><div>` +
      kws.map(k => typeof k === 'string'
        ? `<span class="kw-chip">${escapeHtml(k)}</span>`
        : `<span class="kw-chip" title="${escapeHtml([k.proposer, k.year, k.context].filter(Boolean).join(' | '))}">${escapeHtml(k.word || '')}</span>`
      ).join('') + `</div></div>`;
  }

  // 2〜8. 分析セクション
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
    html += p.status === 'processing'
      ? `<div class="skel"></div><div class="skel" style="width:80%"></div><div class="skel" style="width:90%"></div>`
      : !p._full
        ? `<div class="skel"></div><div class="skel" style="width:80%"></div>`
        : `<div class="empty-analysis">9セクション分析はまだありません（旧データ）。PDFを再アップロードすると生成されます。</div>`;
  }
  return html;
}

function citeView(p) {
  return `
    <div class="cite-label">本文中引用</div>
    <div class="cite-box"><span class="cite-text">${escapeHtml(p.intext || '—')}</span>
      <button class="btn-icon" data-action="copy-intext" data-id="${p.id}">📋</button></div>
    <div class="cite-label">参考文献リスト形式</div>
    <div class="cite-box"><span class="cite-text">${escapeHtml(p.reference || '—')}</span>
      <button class="btn-icon" data-action="copy-ref" data-id="${p.id}">📋</button></div>`;
}

const MEMO_FIELDS = [
  ['memo',     '💡 気づき'],
  ['question', '❓ 疑問・ツッコミ'],
  ['relation', '🔗 自分の研究との関連'],
];

function renderDetailMemos(p) {
  const el = document.getElementById('detail-memos');
  if (el.dataset.id === p.id) return;  // 入力中の再描画を避ける（開き直しで更新）
  el.dataset.id = p.id;
  el.innerHTML = MEMO_FIELDS.map(([field, label]) => {
    const val = field === 'memo' ? (p.memo || '') : ((p.notes || {})[field] || '');
    return `
      <div class="memo-label">${label}</div>
      <textarea class="memo" data-field="${field}" data-id="${p.id}"
        placeholder="...">${escapeHtml(val)}</textarea>`;
  }).join('') + `<div class="memo-hint">自動保存（Ctrl+Enterで即時保存）</div>`;
}

/* ══ SSEアップロード ════════════════════════════════════════════════ */
async function uploadStream(formData, label) {
  if (!apiKey()) { openSettings('APIキーを設定するとアップロードできます'); return; }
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
      break;
    case 'summary':
      p.analysis = { ...p.analysis, ...d };
      delete p.analysis.id;
      break;
    case 'section':
      p.analysis = { ...p.analysis, [d.section]: d.content };
      break;
    case 'done':
      Object.assign(p, d, { _full: true });
      showToast(`✅ 「${(d.meta || {}).title || '論文'}」の解析が完了しました`);
      break;
    case 'error':
      p.status = 'error';
      p._error = d.error;
      break;
  }
  refreshItem(p);
  if (detailId === p.id) { renderDetailHead(p); renderDetailBody(p); }
}

/* ══ 入力（PDF / URL） ══════════════════════════════════════════════ */
function uploadHan() { return hanOverride; }
function setHanOverride(h) {
  hanOverride = h;
  localStorage.setItem('last_han', h);
  document.getElementById('han-chip').textContent = `追加先: ${h}班`;
}

function uploadPdfFiles(files) {
  for (const file of files) {
    if (!file.name.toLowerCase().endsWith('.pdf')) { showToast(`${file.name} はPDFではありません`); continue; }
    const fd = new FormData();
    fd.append('pdf', file);
    fd.append('han', uploadHan());
    uploadStream(fd, file.name);
  }
}

function uploadUrl() {
  const input = document.getElementById('url-input');
  const url = input.value.trim();
  if (!url) { input.focus(); return; }
  const fd = new FormData();
  fd.append('url', url);
  fd.append('han', uploadHan());
  uploadStream(fd, url);
  input.value = '';
}

/* ══ アクション ═════════════════════════════════════════════════════ */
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

/* 参考文献一括コピー（表示中のもの・英語→日本語・第1著者ABC順） */
function exportReferences() {
  const list = visiblePapers().filter(p => p.reference);
  if (list.length === 0) { showToast('コピーする論文がありません'); return; }
  const isJa = p => (p.analysis || {}).language === 'ja'
    || /[぀-ヿ一-鿿]/.test(((p.meta || {}).authors || []).join('') + (p.reference || ''));
  const key = p => firstAuthor(p);
  const sorted = [
    ...list.filter(p => !isJa(p)).sort((x, y) => key(x).localeCompare(key(y))),
    ...list.filter(isJa).sort((x, y) => key(x).localeCompare(key(y), 'ja')),
  ];
  copyToClipboard(sorted.map(p => p.reference).join('\n'), null,
    `参考文献リスト ${sorted.length}件をコピーしました（ABC順）`);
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
      st.textContent = '✅ 接続OK！';
      st.className = 'ok';
      setTimeout(closeSettings, 900);
    } else {
      st.textContent = `❌ ${d.error || '接続できませんでした'}`;
      st.className = 'ng';
    }
  } catch (e) {
    st.textContent = `❌ 通信エラー: ${e.message}`;
    st.className = 'ng';
  }
}

/* ══ イベント配線 ═══════════════════════════════════════════════════ */
// 一覧・詳細内のクリック（委譲）
function handleActionClick(e) {
  const opener = e.target.closest('[data-open]');
  if (opener) { openDetail(opener.dataset.open); return; }

  const btn = e.target.closest('[data-action]');
  if (!btn) return;
  const id = btn.dataset.id;
  const p = findPaper(id);
  switch (btn.dataset.action) {
    case 'copy-intext':  p && copyToClipboard(p.intext || '', btn, p.intext); break;
    case 'copy-ref':     p && copyToClipboard(p.reference || '', btn, '参考文献をコピーしました'); break;
    case 'copy-summary': p && copyToClipboard((p.analysis || {}).simple_summary || (p.meta || {}).summary_ja || '', btn, '要約をコピーしました'); break;
    case 'trash':        trashPaper(id); break;
    case 'restore':      restorePaper(id); break;
    case 'purge':        purgePaper(id); break;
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
    if (p) { renderDetailTabs(); renderDetailBody(p); }
    return;
  }
  handleActionClick(e);
});

// 詳細モーダル内: 班変更・メモ（委譲）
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

// Esc でモーダルを閉じる
document.addEventListener('keydown', e => {
  if (e.key === 'Escape') {
    if (!detailModal.hidden) closeDetail();
    else closeSettings();
  }
});

// 班フィルター（アップロード先も追従）
document.getElementById('filters').addEventListener('click', e => {
  const btn = e.target.closest('.filter-btn');
  if (!btn) return;
  document.querySelectorAll('.filter-btn').forEach(b => b.classList.remove('active'));
  btn.classList.add('active');
  currentHan = btn.dataset.han;
  if (currentHan !== 'all') setHanOverride(currentHan);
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

// ゴミ箱切替
document.getElementById('btn-trash').addEventListener('click', async () => {
  trashMode = !trashMode;
  if (trashMode) await loadTrash();
  renderAll();
});

// アップロードタブ（PDF/URL）・班チップ
document.querySelectorAll('.utab').forEach(tab => {
  tab.addEventListener('click', () => {
    document.querySelectorAll('.utab').forEach(t => t.classList.remove('active'));
    tab.classList.add('active');
    const isPdf = tab.dataset.mode === 'pdf';
    document.getElementById('pane-pdf').hidden = !isPdf;
    document.getElementById('pane-url').hidden = isPdf;
    document.getElementById('upload-hint').textContent = isPdf
      ? 'PDFはこの枠にドラッグ＆ドロップでもOK（追加先は上の班フィルターに連動）'
      : 'arXiv・DOIのURLはGeminiを使わず書誌情報を直接取得します';
  });
});
document.getElementById('han-chip').addEventListener('click', () => {
  setHanOverride(HANS[(HANS.indexOf(hanOverride) + 1) % HANS.length]);
});

// PDF選択・ドラッグ＆ドロップ
document.getElementById('btn-pick').addEventListener('click',
  () => document.getElementById('pdf-input').click());
document.getElementById('pdf-input').addEventListener('change', e => {
  if (e.target.files.length) uploadPdfFiles(e.target.files);
  e.target.value = '';
});
const dropZone = document.getElementById('drop-zone');
dropZone.addEventListener('dragover', e => { e.preventDefault(); dropZone.classList.add('drag'); });
dropZone.addEventListener('dragleave', () => dropZone.classList.remove('drag'));
dropZone.addEventListener('drop', e => {
  e.preventDefault();
  dropZone.classList.remove('drag');
  if (e.dataTransfer.files.length) uploadPdfFiles(e.dataTransfer.files);
});

// URL追加
document.getElementById('btn-url').addEventListener('click', uploadUrl);
document.getElementById('url-input').addEventListener('keydown', e => {
  if (e.key === 'Enter') { e.preventDefault(); uploadUrl(); }
});

// ヘッダー
document.getElementById('btn-export').addEventListener('click', exportReferences);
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
setHanOverride(hanOverride);
updateViewToggle();
loadPapers().then(() => {
  if (!apiKey()) openSettings();
});
