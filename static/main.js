'use strict';

/* ══ 状態 ═══════════════════════════════════════════════════════════ */
let papers = [];          // 新しい順
let currentHan = 'all';
let searchQuery = '';
const tabOverride = {};   // paper.id → このカードだけのタブ選択

const cardsEl  = document.getElementById('cards');
const statusEl = document.getElementById('upload-status');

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

/* 検索ハイライト（エスケープ後に<mark>を差し込む） */
function hl(s) {
  const esc = escapeHtml(s);
  if (!searchQuery) return esc;
  const q = escapeHtml(searchQuery).replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
  return esc.replace(new RegExp(`(${q})`, 'gi'), '<mark>$1</mark>');
}

/* ══ 初期ロード ═════════════════════════════════════════════════════ */
async function loadPapers() {
  const res = await fetch('/api/papers');
  papers = (await res.json()).reverse();   // 新しい順に
  renderAll();
}

/* ══ レンダリング ═══════════════════════════════════════════════════ */
function visiblePapers() {
  const q = searchQuery.toLowerCase();
  return papers.filter(p => {
    if (currentHan !== 'all' && p.han !== currentHan) return false;
    if (!q) return true;
    const m = p.meta || {}, a = p.analysis || {};
    const kwWords = (a.keywords || []).map(k => (typeof k === 'string' ? k : k.word || '')).join(' ');
    const hay = [m.title, (m.authors || []).join(' '), (m.keywords || []).join(' '),
                 kwWords, p.memo, a.theme_oneword].join(' ').toLowerCase();
    return hay.includes(q);
  });
}

function renderAll() {
  const list = visiblePapers();
  const label = document.getElementById('count-label');
  label.textContent = `${papers.length}本` +
    (list.length !== papers.length ? `（表示 ${list.length}）` : '');

  if (list.length === 0) {
    cardsEl.innerHTML = `<div class="empty">${papers.length === 0
      ? '論文がありません。PDFまたはURLを追加してください。'
      : '条件に合う論文がありません。'}</div>`;
    return;
  }
  cardsEl.innerHTML = list.map(cardHTML).join('');
}

/* 1枚だけ再描画（SSE更新用。メモ入力中の値は保持） */
function refreshCard(p) {
  const el = document.getElementById(`card-${p.id}`);
  if (!el) { renderAll(); return; }
  const memoEl = el.querySelector('.memo');
  const focused = memoEl && document.activeElement === memoEl;
  const memoVal = memoEl ? memoEl.value : null;
  el.outerHTML = cardHTML(p);
  if (memoVal !== null) {
    const newMemo = document.querySelector(`#card-${CSS.escape(p.id)} .memo`);
    if (newMemo) { newMemo.value = memoVal; if (focused) newMemo.focus(); }
  }
}

function currentTab(p) {
  return tabOverride[p.id] || localStorage.getItem('card_view') || 'summary';
}

/* ══ カードHTML ═════════════════════════════════════════════════════ */
const SECTION_DEFS = [
  ['abstract_analysis',      '要旨分析'],
  ['argument_structure',     '主張構造（なぜ→なぜ）'],
  ['paragraph_by_paragraph', 'パラグラフ別分析'],
  ['methodology',            '方法論'],
  ['conclusion',             '結論と展望'],
  ['highlights',             'ハイライト（発見・意外な点）'],
  ['critical_evaluation',    '批判的検討（限界・反論）'],
];

function cardHTML(p) {
  const m = p.meta || {}, a = p.analysis || {};
  const processing = p.status === 'processing';
  const tab = currentTab(p);

  const authors = (m.authors || []).slice(0, 3).join(', ') + ((m.authors || []).length > 3 ? ', et al.' : '');
  const journal = [m.journal, m.volume, m.issue ? `(${m.issue})` : '', m.pages ? `pp.${m.pages}` : '']
    .filter(Boolean).join(' ');

  const header = `
    <div class="card-header">
      <span class="han-badge han-${escapeHtml(p.han)}">${escapeHtml(p.han || '?')}班</span>
      <span class="card-title">${m.title ? hl(m.title) : (processing ? '解析中...' : 'タイトル不明')}</span>
      ${processing ? '<span class="processing-chip">解析中</span>' : ''}
    </div>
    <div class="card-authors">${authors ? hl(authors) : (processing ? '' : '著者不明')}</div>
    ${journal || m.year ? `<div class="card-journal">${escapeHtml(journal)} ${m.year ? `(${escapeHtml(m.year)})` : ''}</div>` : ''}
    ${p._error ? `<div class="error-banner">❌ ${escapeHtml(p._error)}</div>` : ''}`;

  const tabs = `
    <div class="card-tabs">
      <button class="ctab ${tab === 'summary' ? 'active' : ''}" data-tab="summary" data-id="${p.id}">サマリー</button>
      <button class="ctab ${tab === 'full' ? 'active' : ''}" data-tab="full" data-id="${p.id}">フル</button>
      <button class="ctab ${tab === 'cite' ? 'active' : ''}" data-tab="cite" data-id="${p.id}">引用</button>
    </div>`;

  const view = tab === 'summary' ? summaryView(p) : tab === 'full' ? fullView(p) : citeView(p);

  return `
<div class="card ${p._error ? 'error' : ''}" id="card-${p.id}">
  ${header}
  ${tabs}
  ${view}
  <div class="btn-row">
    <button class="btn-copy" data-action="copy-intext" data-id="${p.id}">📋 本文引用</button>
    <button class="btn-copy" data-action="copy-ref" data-id="${p.id}">📑 参考文献</button>
    <button class="btn-del" data-action="delete" data-id="${p.id}">🗑 削除</button>
  </div>
  <div class="memo-label">メモ</div>
  <textarea class="memo" data-id="${p.id}" placeholder="気になった点・自分の研究との関連など...">${escapeHtml(p.memo || '')}</textarea>
  <div class="memo-hint">自動保存（Ctrl+Enterで即時保存）</div>
</div>`;
}

function summaryView(p) {
  const m = p.meta || {}, a = p.analysis || {};
  if (p.status === 'processing' && !a.simple_summary && !m.summary_ja) {
    return `<div class="skel" style="width:30%"></div><div class="skel"></div><div class="skel" style="width:85%"></div>`;
  }
  const summary = a.simple_summary || m.summary_ja || '要約なし';
  return `
    ${a.theme_oneword ? `<span class="theme-chip">${hl(a.theme_oneword)}</span>` : ''}
    <div class="summary">${hl(summary)}</div>
    <div style="margin-top:8px">
      <button class="btn-copy" data-action="copy-summary" data-id="${p.id}">📋 要約をコピー</button>
    </div>`;
}

function fullView(p) {
  const m = p.meta || {}, a = p.analysis || {};
  let html = '';

  // 0. メタデータ
  const rows = [
    ['著者', (m.authors || []).join(', ')], ['年', m.year], ['誌名/出版', m.journal || m.publisher],
    ['巻号', [m.volume, m.issue].filter(Boolean).join(' / ')], ['ページ', m.pages],
    ['DOI', m.doi], ['URL', m.url], ['種別', m.source_type], ['言語', a.language],
  ].filter(([, v]) => v);
  html += `<div class="section-block"><h4>メタデータ</h4>
    <div class="meta-table">${rows.map(([k, v]) => `<b>${k}:</b> ${hl(String(v))}`).join('<br>')}</div></div>`;

  // 1. キーワード（Gemini分析版があれば優先、なければメタデータ版）
  const kws = a.keywords;
  if (kws && kws.length) {
    html += `<div class="section-block"><h4>キーワード</h4><div>` +
      kws.map(k => typeof k === 'string'
        ? `<span class="kw-chip">${hl(k)}</span>`
        : `<span class="kw-chip" title="${escapeHtml([k.proposer, k.year, k.context].filter(Boolean).join(' | '))}">${hl(k.word || '')}</span>`
      ).join('') + `</div></div>`;
  } else if ((m.keywords || []).length) {
    html += `<div class="section-block"><h4>キーワード</h4><div>` +
      m.keywords.map(k => `<span class="kw-chip">${hl(k)}</span>`).join('') + `</div></div>`;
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
        v.map(r => `<tr><td>${escapeHtml(r.page_range || '')}</td><td>${hl(r.thesis || '')}</td>
          <td>${escapeHtml(r.figures || '')}</td><td>${hl(r.rationale || '')}</td></tr>`).join('') +
        `</table></div></div>`;
    } else {
      html += `<div class="section-block"><h4>${label}</h4>
        <div class="section-body">${hl(typeof v === 'string' ? v : JSON.stringify(v, null, 1))}</div></div>`;
    }
  }

  if (!hasAnalysis) {
    html += p.status === 'processing'
      ? `<div class="skel"></div><div class="skel" style="width:80%"></div><div class="skel" style="width:90%"></div>`
      : `<div class="empty-analysis">9セクション分析はまだありません（旧データ）。PDFを再アップロードすると生成されます。</div>`;
  }
  return html;
}

function citeView(p) {
  return `
    <div class="cite-label">本文中引用</div>
    <div class="cite-box"><span class="cite-text">${escapeHtml(p.intext || '—')}</span>
      <button class="btn-copy" data-action="copy-intext" data-id="${p.id}">📋</button></div>
    <div class="cite-label">参考文献リスト形式</div>
    <div class="cite-box"><span class="cite-text">${escapeHtml(p.reference || '—')}</span>
      <button class="btn-copy" data-action="copy-ref" data-id="${p.id}">📋</button></div>`;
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
      Object.assign(p, d);
      showToast(`✅ 「${(d.meta || {}).title || '論文'}」の解析が完了しました`);
      break;
    case 'error':
      p.status = 'error';
      p._error = d.error;
      break;
  }
  refreshCard(p);
}

/* ══ 入力（PDF / URL） ══════════════════════════════════════════════ */
function requireHan() {
  const han = document.getElementById('han-select').value;
  if (!han) {
    showToast('先に班（A〜D）を選択してください');
    document.getElementById('han-select').focus();
  }
  return han;
}

function uploadPdfFiles(files) {
  const han = requireHan();
  if (!han) return;
  for (const file of files) {
    if (!file.name.toLowerCase().endsWith('.pdf')) { showToast(`${file.name} はPDFではありません`); continue; }
    const fd = new FormData();
    fd.append('pdf', file);
    fd.append('han', han);
    uploadStream(fd, file.name);
  }
}

function uploadUrl() {
  const han = requireHan();
  if (!han) return;
  const input = document.getElementById('url-input');
  const url = input.value.trim();
  if (!url) { input.focus(); return; }
  const fd = new FormData();
  fd.append('url', url);
  fd.append('han', han);
  uploadStream(fd, url);
  input.value = '';
}

/* ══ 各種アクション ═════════════════════════════════════════════════ */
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

async function saveMemo(id, memo, notify = false) {
  await fetch(`/api/papers/${id}`, {
    method: 'PATCH', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ memo }),
  });
  const p = papers.find(x => x.id === id);
  if (p) p.memo = memo;
  if (notify) showToast('メモを保存しました');
}

async function deletePaper(id) {
  const p = papers.find(x => x.id === id);
  if (!confirm(`「${(p?.meta || {}).title || 'この論文'}」を削除しますか？`)) return;
  await fetch(`/api/papers/${id}`, { method: 'DELETE' });
  papers = papers.filter(x => x.id !== id);
  renderAll();
  showToast('削除しました');
}

/* 参考文献一括コピー（表示中のもの・英語→日本語・第1著者ABC順） */
function exportReferences() {
  const list = visiblePapers().filter(p => p.reference);
  if (list.length === 0) { showToast('コピーする論文がありません'); return; }
  const isJa = p => (p.analysis || {}).language === 'ja'
    || /[぀-ヿ一-鿿]/.test(((p.meta || {}).authors || []).join('') + (p.reference || ''));
  const key = p => (((p.meta || {}).authors || [])[0] || 'zzz').toLowerCase();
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
// カード内クリック（委譲）
cardsEl.addEventListener('click', e => {
  const btn = e.target.closest('[data-action], .ctab');
  if (!btn) return;
  const id = btn.dataset.id;
  const p = papers.find(x => x.id === id);

  if (btn.classList.contains('ctab')) {
    tabOverride[id] = btn.dataset.tab;
    localStorage.setItem('card_view', btn.dataset.tab);  // 次回のデフォルトにも
    if (p) refreshCard(p);
    return;
  }
  if (!p) return;
  switch (btn.dataset.action) {
    case 'copy-intext':  copyToClipboard(p.intext || '', btn, p.intext); break;
    case 'copy-ref':     copyToClipboard(p.reference || '', btn, '参考文献をコピーしました'); break;
    case 'copy-summary': copyToClipboard((p.analysis || {}).simple_summary || (p.meta || {}).summary_ja || '', btn, '要約をコピーしました'); break;
    case 'delete':       deletePaper(id); break;
  }
});

// メモ（委譲・800msデバウンス＋Ctrl+Enter）
const memoDebounce = {};
cardsEl.addEventListener('input', e => {
  if (!e.target.classList.contains('memo')) return;
  const id = e.target.dataset.id;
  (memoDebounce[id] ||= debounce(v => saveMemo(id, v), 800))(e.target.value);
});
cardsEl.addEventListener('keydown', e => {
  if (e.target.classList.contains('memo') && e.key === 'Enter' && (e.ctrlKey || e.metaKey)) {
    e.preventDefault();
    saveMemo(e.target.dataset.id, e.target.value, true);
  }
});

// 班フィルター
document.getElementById('filters').addEventListener('click', e => {
  const btn = e.target.closest('.filter-btn');
  if (!btn) return;
  document.querySelectorAll('.filter-btn').forEach(b => b.classList.remove('active'));
  btn.classList.add('active');
  currentHan = btn.dataset.han;
  renderAll();
});

// 検索（150msデバウンス）
document.getElementById('search').addEventListener('input',
  debounce(e => { searchQuery = e.target.value.trim(); renderAll(); }, 150));

// アップロードタブ（PDF/URL）
document.querySelectorAll('.utab').forEach(tab => {
  tab.addEventListener('click', () => {
    document.querySelectorAll('.utab').forEach(t => t.classList.remove('active'));
    tab.classList.add('active');
    const isPdf = tab.dataset.mode === 'pdf';
    document.getElementById('pane-pdf').hidden = !isPdf;
    document.getElementById('pane-url').hidden = isPdf;
    document.getElementById('upload-hint').textContent = isPdf
      ? 'PDFはこの枠にドラッグ＆ドロップでもOK'
      : 'arXiv・DOIのURLはGeminiを使わず書誌情報を直接取得します';
  });
});

// PDF選択
document.getElementById('btn-pick').addEventListener('click',
  () => document.getElementById('pdf-input').click());
document.getElementById('pdf-input').addEventListener('change', e => {
  if (e.target.files.length) uploadPdfFiles(e.target.files);
  e.target.value = '';
});

// ドラッグ＆ドロップ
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

// ヘッダーのボタン
document.getElementById('btn-export').addEventListener('click', exportReferences);
document.getElementById('btn-settings').addEventListener('click', () => openSettings());

// モーダル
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
loadPapers().then(() => {
  if (!apiKey()) openSettings();
});
