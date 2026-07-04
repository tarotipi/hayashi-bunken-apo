'use strict';

/* ══ 状態 ═══════════════════════════════════════════════════════════ */
let stakeholders = [];
let hanFilter = 'all';
let regionFilter = 'all';
let view = localStorage.getItem('appt_view') || 'list';
let detailId = null;      // 開いている詳細のid
let creating = false;     // 新規作成モード
let draft = {};           // 新規作成フォームの値
const openMinutes = new Set();  // 議事録を開いている面談id

const contentEl = document.getElementById('content');
const weekBarEl = document.getElementById('week-bar');
const modalEl = document.getElementById('sh-modal');
const modalBox = document.getElementById('sh-modal-box');

const HANS = ['A', 'B', 'C', 'D'];
const REGION_LABEL = { domestic: '国内', philippines: '🇵🇭 フィリピン' };
const STATUS_LABEL = { not_started: '未着手', contacting: '連絡中', confirmed: 'アポ確定', met: '面談済み' };
const EVENT_LABEL = { emailed: '✉️ メールした', referral_asked: '🤝 紹介を頼んだ', met: '👥 会った' };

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
const findSh = id => stakeholders.find(x => x.id === id);

const WEEKDAYS = '日月火水木金土';
function fmtDT(iso) {  // "2026-07-10T14:00" → "7/10(金) 14:00"
  const d = new Date(iso);
  if (isNaN(d)) return escapeHtml(iso);
  return `${d.getMonth() + 1}/${d.getDate()}(${WEEKDAYS[d.getDay()]}) ` +
    `${String(d.getHours()).padStart(2, '0')}:${String(d.getMinutes()).padStart(2, '0')}`;
}
function todayStart() { const d = new Date(); d.setHours(0, 0, 0, 0); return d; }
function endOfWeek() {  // 今週の日曜 23:59（月曜始まり）
  const d = new Date();
  const mon0 = (d.getDay() + 6) % 7;
  const s = new Date(d);
  s.setDate(d.getDate() + (6 - mon0));
  s.setHours(23, 59, 59, 999);
  return s;
}
function todayISO() { return new Date().toISOString().slice(0, 10); }

async function api(method, path, body) {
  const res = await fetch(path, {
    method,
    headers: body ? { 'Content-Type': 'application/json' } : undefined,
    body: body ? JSON.stringify(body) : undefined,
  });
  if (!res.ok) {
    let msg = `HTTP ${res.status}`;
    try { msg = (await res.json()).error || msg; } catch {}
    showToast(`❌ ${msg}`);
    throw new Error(msg);
  }
  return res.json();
}

async function reload() {
  stakeholders = await api('GET', '/api/appt/stakeholders');
  render();
  if (detailId && !creating) {
    if (findSh(detailId)) renderDetail();
    else closeModal();
  }
}

/* ══ 準備状況・緊急度 ═══════════════════════════════════════════════ */
function nextMeetingOf(s) {
  if (!s.next_meeting_at) return null;
  return s.meetings.find(m => m.datetime === s.next_meeting_at) || null;
}

function prepHTML(tasks) {
  const undone = (tasks || []).filter(t => !t.done);
  if (!(tasks || []).length) return '';
  if (!undone.length) return '<span class="prep ok">✅ 準備OK</span>';
  return `<span class="prep warn">⚠ ${escapeHtml(undone[0].label)}` +
    `${undone.length > 1 ? ` ほか${undone.length - 1}件` : ''} 未</span>`;
}

/* 並び順: 今週会う人(準備未完了→完了) → それ以降の予定 → 連絡中 → 未着手 → 面談済み */
function urgencyGroup(s) {
  const nm = s.next_meeting_at ? new Date(s.next_meeting_at) : null;
  if (nm && nm <= endOfWeek()) return s.prep_remaining > 0 ? 0 : 1;
  if (nm) return 2;
  if (s.status === 'contacting') return 3;
  if (s.status === 'not_started') return 4;
  return 5;  // met
}
function sortByUrgency(list) {
  return [...list].sort((a, b) => {
    const ga = urgencyGroup(a), gb = urgencyGroup(b);
    if (ga !== gb) return ga - gb;
    if (ga <= 2) return (a.next_meeting_at || '').localeCompare(b.next_meeting_at || '');
    return (b.added_at || '').localeCompare(a.added_at || '');
  });
}

/* ══ フィルター ═════════════════════════════════════════════════════ */
function visibleStakeholders() {
  return stakeholders.filter(s =>
    (hanFilter === 'all' || s.han === hanFilter) &&
    (regionFilter === 'all' || s.region === regionFilter));
}

/* ══ レンダリング ═══════════════════════════════════════════════════ */
function render() {
  const list = visibleStakeholders();
  document.getElementById('count-label').textContent =
    `${stakeholders.length}人` + (list.length !== stakeholders.length ? `（表示 ${list.length}）` : '');
  document.querySelectorAll('#view-toggle [data-view]').forEach(b =>
    b.classList.toggle('active', b.dataset.view === view));

  weekBarEl.style.display = view === 'list' ? '' : 'none';
  if (view === 'list') {
    weekBarEl.innerHTML = weekBarHTML(list);
    contentEl.innerHTML = listHTML(list);
  } else {
    contentEl.innerHTML = scheduleHTML(list);
  }
}

/* ── 今週の要約バー ── */
function weekBarHTML(list) {
  const items = [];
  for (const s of list) {
    for (const m of s.meetings) {
      const d = new Date(m.datetime);
      if (d >= todayStart() && d <= endOfWeek()) items.push({ s, m, d });
    }
  }
  items.sort((a, b) => a.d - b.d);
  if (!items.length) return '<div class="week-bar empty-week">📅 今週の面談はありません</div>';
  // 1件1行（長い名前・タスク名でも折り返しで欠けないように）
  const parts = items.map(({ s, m }) => {
    const undone = m.tasks.filter(t => !t.done);
    const prep = undone.length
      ? `<b class="warn">${escapeHtml(undone[0].label)}${undone.length > 1 ? ` ほか${undone.length - 1}件` : ''} 未</b>`
      : '<b class="ok">準備OK</b>';
    return `<div class="week-item" data-open="${s.id}">` +
      `<span class="week-when">${fmtDT(m.datetime)}</span> ${escapeHtml(s.name)}（${prep}）</div>`;
  });
  return `<div class="week-bar"><div class="week-head">📅 今週の面談 ${items.length}件</div>${parts.join('')}</div>`;
}

/* ── 一覧ビュー ── */
function listHTML(list) {
  if (!list.length) {
    return `<div class="empty">${stakeholders.length === 0
      ? 'まだ登録がありません。「＋ ステークホルダー追加」から始めてください。'
      : '条件に合う人がいません。'}</div>`;
  }
  return `<div class="view-list">` + sortByUrgency(list).map(rowHTML).join('') + `</div>`;
}

function rowHTML(s) {
  const nm = nextMeetingOf(s);
  const approach = s.approach === 'referral'
    ? `紹介${s.referrer ? `: ${escapeHtml(s.referrer)}` : ''}` : '直アポ';
  return `
<div class="row sh-row" data-open="${s.id}">
  <div class="row-main">
    <div class="row-title">${escapeHtml(s.name)}<span class="sh-aff">${escapeHtml(s.affiliation || '')}</span></div>
    <div class="row-sub">
      <span class="region-chip rg-${escapeHtml(s.region)}">${REGION_LABEL[s.region] || s.region}</span>
      ${approach}${s.reason ? ` · ${escapeHtml(s.reason)}` : ''}
    </div>
  </div>
  <div class="next-mt ${nm ? '' : 'none'}">
    ${nm ? `📅 ${fmtDT(nm.datetime)}${prepHTML(nm.tasks)}` : '予定なし'}
  </div>
  <span class="status-badge st-${escapeHtml(s.status)}">${STATUS_LABEL[s.status] || s.status}</span>
  <span class="han-badge han-${escapeHtml(s.han)}">${escapeHtml(s.han || '?')}</span>
</div>`;
}

/* ── スケジュールビュー ── */
function scheduleHTML(list) {
  const items = [];
  for (const s of list) for (const m of s.meetings) items.push({ s, m, d: new Date(m.datetime) });
  if (!items.length) return '<div class="notice">面談の予定はまだありません。ステークホルダーの詳細から追加できます。</div>';

  const upcoming = items.filter(i => i.d >= todayStart()).sort((a, b) => a.d - b.d);
  const past = items.filter(i => i.d < todayStart()).sort((a, b) => b.d - a.d);

  let html = '';
  let lastDate = '';
  for (const { s, m, d } of upcoming) {
    const dateKey = `${d.getMonth() + 1}月${d.getDate()}日（${WEEKDAYS[d.getDay()]}）`;
    if (dateKey !== lastDate) { html += `<div class="sched-date">${dateKey}</div>`; lastDate = dateKey; }
    html += schedRowHTML(s, m, d, false);
  }
  if (!upcoming.length) html += '<div class="notice">これからの面談はありません。</div>';
  if (past.length) {
    html += `<div class="sched-past-head">過去の面談（${past.length}件）</div>`;
    html += past.map(({ s, m, d }) => schedRowHTML(s, m, d, true)).join('');
  }
  return html;
}

function schedRowHTML(s, m, d, isPast) {
  const time = `${String(d.getHours()).padStart(2, '0')}:${String(d.getMinutes()).padStart(2, '0')}`;
  const loc = m.location_type === 'online'
    ? (m.meeting_url
        ? `💻 オンライン <a class="mt-open-url" href="${escapeHtml(m.meeting_url)}" target="_blank" rel="noopener" onclick="event.stopPropagation()">🔗 開く</a>`
        : '💻 オンライン')
    : `📍 ${escapeHtml(m.location_detail || '対面')}`;
  const dateStr = isPast ? `${d.getMonth() + 1}/${d.getDate()} ` : '';
  return `
<div class="sched-row ${isPast ? 'past' : ''}" data-open="${s.id}">
  <span class="sched-time">${dateStr}${time}</span>
  <div class="sched-who">
    ${escapeHtml(s.name)}<span class="sh-aff">${escapeHtml(s.affiliation || '')}</span>
  </div>
  <span class="sched-loc">${loc}</span>
  ${isPast ? (m.minutes ? '<span class="prep ok">📝 議事録あり</span>' : '') : prepHTML(m.tasks)}
  <span class="han-badge han-${escapeHtml(s.han)}">${escapeHtml(s.han || '?')}</span>
</div>`;
}

/* ══ 詳細 / 新規作成モーダル ════════════════════════════════════════ */
function formHTML(s) {
  return `<div class="meta-form">
    <label>名前 *</label><input data-f="name" value="${escapeHtml(s.name || '')}">
    <label>所属・肩書き</label><input data-f="affiliation" value="${escapeHtml(s.affiliation || '')}">
    <label>班</label>
    <select data-f="han">${HANS.map(h =>
      `<option value="${h}" ${s.han === h ? 'selected' : ''}>${h}班</option>`).join('')}</select>
    <label>区分</label>
    <select data-f="region">
      <option value="domestic" ${s.region !== 'philippines' ? 'selected' : ''}>国内（渡航前に会う）</option>
      <option value="philippines" ${s.region === 'philippines' ? 'selected' : ''}>フィリピン（現地で会う）</option>
    </select>
    <label>アプローチ</label>
    <select data-f="approach">
      <option value="direct" ${s.approach !== 'referral' ? 'selected' : ''}>直アポ</option>
      <option value="referral" ${s.approach === 'referral' ? 'selected' : ''}>紹介</option>
    </select>
    ${s.approach === 'referral'
      ? `<label>紹介者</label><input data-f="referrer" value="${escapeHtml(s.referrer || '')}">`
      : ''}
    <label>会いたい理由</label><textarea data-f="reason" class="memo" rows="2">${escapeHtml(s.reason || '')}</textarea>
    <label>連絡先</label><input data-f="contact" value="${escapeHtml(s.contact || '')}" placeholder="メール / LINE など">
  </div>`;
}

function openNew() {
  creating = true;
  detailId = null;
  draft = {
    name: '', affiliation: '',
    han: hanFilter !== 'all' ? hanFilter : 'A',
    region: regionFilter !== 'all' ? regionFilter : 'domestic',
    approach: 'direct', referrer: '', reason: '', contact: '',
  };
  renderCreate();
  modalEl.hidden = false;
}

function renderCreate() {
  modalBox.innerHTML = `
    <div class="detail-toprow">
      <span class="detail-title" style="font-size:15px">ステークホルダーを追加</span>
      <button class="detail-close" data-act="close" title="閉じる">✕</button>
    </div>
    ${formHTML(draft)}
    <div class="modal-actions" style="margin-top:14px">
      <button class="btn-primary" data-act="create">作成する</button>
      <button class="btn-plain" data-act="close">キャンセル</button>
    </div>`;
}

function openDetail(id) {
  creating = false;
  detailId = id;
  renderDetail();
  modalEl.hidden = false;
}
function closeModal() {
  detailId = null;
  creating = false;
  modalEl.hidden = true;
}

function renderDetail() {
  const s = findSh(detailId);
  if (!s) { closeModal(); return; }
  modalBox.innerHTML = `
    <div class="detail-toprow">
      <span class="status-badge st-${escapeHtml(s.status)}">${STATUS_LABEL[s.status] || s.status}</span>
      <select class="han-select-sm" id="st-ovr" title="状態は事実から自動判定されます。違う場合だけ手で選んでください">
        <option value="">状態: 自動判定</option>
        ${Object.entries(STATUS_LABEL).map(([k, v]) =>
          `<option value="${k}" ${s.status_override === k ? 'selected' : ''}>手動: ${v}</option>`).join('')}
      </select>
      <button class="btn-icon danger" data-act="delete">🗑 削除</button>
      <button class="detail-close" data-act="close" title="閉じる">✕</button>
    </div>
    <div class="sh-section first">
      <h4>👤 基本情報</h4>
      ${formHTML(s)}
    </div>

    <div class="sh-section">
      <h4>📌 接点の記録<span class="h4-note">（状態の自動判定に使われます）</span></h4>
      <div>${s.events.map(e => `
        <span class="event-chip">${EVENT_LABEL[e.type] || e.type} ${escapeHtml((e.event_date || '').slice(0, 10))}
          <button data-del-event="${e.id}" title="削除">✕</button></span>`).join('') || ''}
      </div>
      <div class="event-add">
        <input type="date" id="ev-date" value="${todayISO()}">
        ${Object.entries(EVENT_LABEL).map(([k, v]) =>
          `<button class="btn-icon" data-add-event="${k}">${v}</button>`).join('')}
      </div>
    </div>

    <div class="sh-section">
      <h4>🗓 面談</h4>
      ${s.meetings.map(m => meetingCardHTML(m)).join('') ||
        '<div class="empty-analysis" style="margin-bottom:10px">面談はまだありません</div>'}
      <div class="meeting-add">
        <input type="datetime-local" id="new-mt-dt">
        <button class="btn-primary" data-act="add-meeting">＋ 面談を追加</button>
      </div>
    </div>`;
}

const MINUTES_PLACEHOLDER = '日時：\n出席者：\n話したこと：\n決まったこと：\n次にやること：';

function meetingCardHTML(m) {
  const isPast = new Date(m.datetime) < new Date();
  const online = m.location_type === 'online';
  return `
<div class="meeting-card ${isPast ? 'past' : ''}">
  <div class="mt-row">
    <input type="datetime-local" class="mt-dt" data-mid="${m.id}" value="${escapeHtml((m.datetime || '').slice(0, 16))}">
    <select class="mt-loc" data-mid="${m.id}">
      <option value="in_person" ${online ? '' : 'selected'}>📍 対面</option>
      <option value="online" ${online ? 'selected' : ''}>💻 オンライン</option>
    </select>
    <button class="btn-icon danger mt-del" data-mid="${m.id}" title="この面談を削除">🗑</button>
  </div>
  <div class="mt-row">
    ${online
      ? `<input class="mt-text mt-url" data-mid="${m.id}" placeholder="ミーティングURL（Zoom / Meet など）" value="${escapeHtml(m.meeting_url || '')}">
         ${m.meeting_url ? `<a class="mt-open-url" href="${escapeHtml(m.meeting_url)}" target="_blank" rel="noopener">🔗 開く</a>` : ''}`
      : `<input class="mt-text mt-place" data-mid="${m.id}" placeholder="場所" value="${escapeHtml(m.location_detail || '')}">`}
  </div>
  <div class="mt-tasks">
    ${m.tasks.map(t => `
      <label class="task ${t.done ? 'done' : ''}">
        <input type="checkbox" class="task-done" data-tid="${t.id}" ${t.done ? 'checked' : ''}>
        <span>${escapeHtml(t.label)}</span>
        <button class="task-del" data-tid="${t.id}" title="タスクを削除">✕</button>
      </label>`).join('')}
    <input class="task-new" data-mid="${m.id}" placeholder="＋ 準備タスクを追加（Enterで確定）">
  </div>
  <button class="btn-icon minutes-toggle" data-mid="${m.id}">📝 議事録${(m.minutes || '').trim() ? '（記入あり）' : ''}</button>
  <textarea class="minutes-ta" data-mid="${m.id}" ${openMinutes.has(m.id) ? '' : 'hidden'}
    placeholder="${MINUTES_PLACEHOLDER}">${escapeHtml(m.minutes || '')}</textarea>
</div>`;
}

/* ══ 保存処理 ═══════════════════════════════════════════════════════ */
const debounces = {};

async function patchStakeholder(id, fields) {
  const fresh = await api('PATCH', `/api/appt/stakeholders/${id}`, fields);
  const i = stakeholders.findIndex(x => x.id === id);
  if (i >= 0) stakeholders[i] = fresh;
  return fresh;
}

/* ══ イベント配線 ═══════════════════════════════════════════════════ */
// 一覧・今週バー・スケジュール：クリックで詳細
document.querySelector('main').addEventListener('click', e => {
  const opener = e.target.closest('[data-open]');
  if (opener) openDetail(opener.dataset.open);
});

// ヘッダー
document.getElementById('btn-add').addEventListener('click', openNew);
document.getElementById('han-filters').addEventListener('click', e => {
  const btn = e.target.closest('.filter-btn');
  if (!btn) return;
  document.querySelectorAll('#han-filters .filter-btn').forEach(b => b.classList.remove('active'));
  btn.classList.add('active');
  hanFilter = btn.dataset.han;
  render();
});
document.getElementById('region-filters').addEventListener('click', e => {
  const btn = e.target.closest('.filter-btn');
  if (!btn) return;
  document.querySelectorAll('#region-filters .filter-btn').forEach(b => b.classList.remove('active'));
  btn.classList.add('active');
  regionFilter = btn.dataset.region;
  render();
});
document.getElementById('view-toggle').addEventListener('click', e => {
  const btn = e.target.closest('[data-view]');
  if (!btn) return;
  view = btn.dataset.view;
  localStorage.setItem('appt_view', view);
  render();
});

// モーダル：クリック系（委譲）
modalEl.addEventListener('click', async e => {
  if (e.target === modalEl) { closeModal(); return; }
  const act = e.target.closest('[data-act]')?.dataset.act;

  if (act === 'close') { closeModal(); return; }

  if (act === 'create') {
    if (!draft.name.trim()) { showToast('名前を入力してください'); return; }
    const created = await api('POST', '/api/appt/stakeholders', draft);
    creating = false;
    detailId = created.id;
    await reload();
    showToast(`✅ ${created.name} さんを追加しました`);
    return;
  }
  if (act === 'delete') {
    const s = findSh(detailId);
    if (!confirm(`「${s?.name || ''}」を削除しますか？\n面談・議事録・タスクもすべて消えます。`)) return;
    await api('DELETE', `/api/appt/stakeholders/${detailId}`);
    closeModal();
    await reload();
    showToast('削除しました');
    return;
  }
  if (act === 'add-meeting') {
    const dt = document.getElementById('new-mt-dt').value;
    if (!dt) { showToast('面談の日時を入力してください'); return; }
    await api('POST', `/api/appt/stakeholders/${detailId}/meetings`, { datetime: dt });
    await reload();
    showToast('📅 面談を追加しました（定番の準備タスク3件入り）');
    return;
  }

  const addEv = e.target.closest('[data-add-event]');
  if (addEv) {
    const date = document.getElementById('ev-date').value || todayISO();
    await api('POST', `/api/appt/stakeholders/${detailId}/events`,
      { type: addEv.dataset.addEvent, event_date: date });
    await reload();
    return;
  }
  const delEv = e.target.closest('[data-del-event]');
  if (delEv) {
    await api('DELETE', `/api/appt/events/${delEv.dataset.delEvent}`);
    await reload();
    return;
  }
  const mtDel = e.target.closest('.mt-del');
  if (mtDel) {
    if (!confirm('この面談を削除しますか？（議事録・タスクも消えます）')) return;
    await api('DELETE', `/api/appt/meetings/${mtDel.dataset.mid}`);
    await reload();
    return;
  }
  const taskDel = e.target.closest('.task-del');
  if (taskDel) {
    e.preventDefault();
    await api('DELETE', `/api/appt/tasks/${taskDel.dataset.tid}`);
    await reload();
    return;
  }
  const minToggle = e.target.closest('.minutes-toggle');
  if (minToggle) {
    const mid = minToggle.dataset.mid;
    openMinutes.has(mid) ? openMinutes.delete(mid) : openMinutes.add(mid);
    renderDetail();
    return;
  }
});

// モーダル：変更系（委譲）
modalEl.addEventListener('change', async e => {
  const t = e.target;

  // 基本情報フォームのselect（新規/編集共通）
  const f = t.dataset.f;
  if (f && t.tagName === 'SELECT') {
    if (creating) {
      draft[f] = t.value;
      if (f === 'approach') renderCreate();  // 紹介者欄の出し分け
      return;
    }
    await patchStakeholder(detailId, { [f]: t.value });
    render();
    if (f === 'approach') renderDetail();
    return;
  }
  // 状態の手動上書き
  if (t.id === 'st-ovr') {
    await patchStakeholder(detailId, { status_override: t.value });
    render();
    renderDetail();
    return;
  }
  // 面談：日時・場所種別
  if (t.classList.contains('mt-dt')) {
    if (!t.value) return;
    await api('PATCH', `/api/appt/meetings/${t.dataset.mid}`, { datetime: t.value });
    await reload();
    return;
  }
  if (t.classList.contains('mt-loc')) {
    await api('PATCH', `/api/appt/meetings/${t.dataset.mid}`, { location_type: t.value });
    await reload();
    return;
  }
  // 準備タスクのチェック
  if (t.classList.contains('task-done')) {
    await api('PATCH', `/api/appt/tasks/${t.dataset.tid}`, { done: t.checked });
    await reload();
    return;
  }
});

// モーダル：テキスト入力（デバウンス保存、再描画しない＝入力を邪魔しない）
modalEl.addEventListener('input', e => {
  const t = e.target;
  const f = t.dataset.f;
  if (f && t.tagName !== 'SELECT') {
    if (creating) { draft[f] = t.value; return; }
    const s = findSh(detailId);
    if (s) s[f] = t.value;
    const id = detailId;
    debounces[`sh:${id}:${f}`] ||= debounce(async () => {
      await patchStakeholder(id, { [f]: findSh(id)?.[f] ?? '' });
      render();  // 一覧の名前など反映（モーダルは触らない）
    }, 600);
    debounces[`sh:${id}:${f}`]();
    return;
  }
  if (t.classList.contains('mt-url') || t.classList.contains('mt-place')) {
    const mid = t.dataset.mid;
    const field = t.classList.contains('mt-url') ? 'meeting_url' : 'location_detail';
    const val = t.value;
    const s = findSh(detailId);
    const m = s?.meetings.find(x => x.id === mid);
    if (m) m[field] = val;
    debounces[`mt:${mid}:${field}`] ||= debounce(async () => {
      await api('PATCH', `/api/appt/meetings/${mid}`, { [field]: m ? m[field] : val });
    }, 600);
    debounces[`mt:${mid}:${field}`]();
    return;
  }
  if (t.classList.contains('minutes-ta')) {
    const mid = t.dataset.mid;
    const s = findSh(detailId);
    const m = s?.meetings.find(x => x.id === mid);
    if (m) m.minutes = t.value;
    debounces[`min:${mid}`] ||= debounce(async () => {
      await api('PATCH', `/api/appt/meetings/${mid}`, { minutes: m ? m.minutes : t.value });
    }, 800);
    debounces[`min:${mid}`]();
    return;
  }
});

// タスク追加（Enter）
modalEl.addEventListener('keydown', async e => {
  if (e.target.classList.contains('task-new') && e.key === 'Enter') {
    e.preventDefault();
    const label = e.target.value.trim();
    if (!label) return;
    await api('POST', `/api/appt/meetings/${e.target.dataset.mid}/tasks`, { label });
    await reload();
  }
});

// Esc
document.addEventListener('keydown', e => {
  if (e.key === 'Escape' && !modalEl.hidden) closeModal();
});

/* ══ 起動 ═══════════════════════════════════════════════════════════ */
// deep link: ?view=schedule でスケジュールビュー、?sh=<id> で詳細を直接開く
const _qs = new URLSearchParams(location.search);
if (_qs.get('view') === 'schedule') view = 'schedule';
reload().then(() => {
  const sh = _qs.get('sh');
  if (sh && findSh(sh)) openDetail(sh);
});
