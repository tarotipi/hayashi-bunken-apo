'use strict';

/* ══ 状態 ═══════════════════════════════════════════════════════════ */
let stakeholders = [];
let hanFilter = 'all';
let regionFilter = 'all';
let view = localStorage.getItem('appt_view') || 'list';
let detailId = null;      // 開いている詳細のid
let modalTab = 'info';    // info（基本情報） | meetings（ミーティング）
let creating = false;     // 新規作成モード
let draft = {};           // 新規作成フォームの値
let addingMeeting = false;   // ミーティング追加フォームの表示中か
let attrCustom = false;      // 属性の自由入力モード（明示管理。値からの導出はバグる）
let calOffset = 0;           // カレンダーの表示月（今月からのオフセット）
const openMinutes = new Set();  // 議事録を開いているミーティングid

const contentEl = document.getElementById('content');
const weekBarEl = document.getElementById('week-bar');
const modalEl = document.getElementById('sh-modal');
const modalBox = document.getElementById('sh-modal-box');

const HANS = ['A', 'B', 'C', 'D'];
const REGION_LABEL = { domestic: '国内', philippines: '🇵🇭 フィリピン' };
const STATUS_LABEL = { not_started: '未着手', contacting: '連絡中', confirmed: 'アポ確定', met: '実施済み' };
const EVENT_LABEL = { emailed: '✉️ メールした', referral_asked: '🤝 紹介を頼んだ', met: '👥 会った' };
const KIND_LABEL = { org: '🏢 団体・組織', person: '👤 個人' };
const PRESET_ATTRS = ['学術関係者', 'NGO・NPO', '企業', '行政・公的機関',
                      '紹介者・仲介者', 'エンドユーザー', '地域の統治組織'];

/* ══ ユーティリティ ═════════════════════════════════════════════════ */
function escapeHtml(s) {
  return String(s ?? '').replace(/[&<>"']/g,
    c => ({ '&':'&amp;', '<':'&lt;', '>':'&gt;', '"':'&quot;', "'":'&#39;' }[c]));
}
/* href属性用: javascript:/data:等の実行可能スキームを弾く（許可: http/https/mailto） */
function safeHref(url) {
  const u = String(url ?? '').trim();
  if (/^(https?:|mailto:)/i.test(u)) return escapeHtml(u);
  if (/^\/\//.test(u)) return escapeHtml('https:' + u);
  if (u && !/^[a-z][a-z0-9+.-]*:/i.test(u)) return escapeHtml(u);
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
const findSh = id => stakeholders.find(x => x.id === id);

const WEEKDAYS = '日月火水木金土';
function fmtDT(iso) {
  const d = new Date(iso);
  if (isNaN(d)) return escapeHtml(iso);
  return `${d.getMonth() + 1}/${d.getDate()}(${WEEKDAYS[d.getDay()]}) ` +
    `${String(d.getHours()).padStart(2, '0')}:${String(d.getMinutes()).padStart(2, '0')}`;
}
function todayStart() { const d = new Date(); d.setHours(0, 0, 0, 0); return d; }
function endOfWeek() {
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

/* 並び順: 今週会う人(準備未完了→完了) → それ以降の予定 → 連絡中 → 未着手 → 実施済み */
function urgencyGroup(s) {
  const nm = s.next_meeting_at ? new Date(s.next_meeting_at) : null;
  if (nm && nm <= endOfWeek()) return s.prep_remaining > 0 ? 0 : 1;
  if (nm) return 2;
  if (s.status === 'contacting') return 3;
  if (s.status === 'not_started') return 4;
  return 5;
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
    `ステークホルダー ${stakeholders.length}件` + (list.length !== stakeholders.length ? `（表示 ${list.length}）` : '');
  document.querySelectorAll('#view-toggle [data-view]').forEach(b =>
    b.classList.toggle('active', b.dataset.view === view));

  weekBarEl.style.display = view === 'list' ? '' : 'none';
  if (view === 'list') {
    weekBarEl.innerHTML = weekBarHTML(list);
    contentEl.innerHTML = listHTML(list);
  } else {
    contentEl.innerHTML = calendarHTML(list);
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
  if (!items.length) return '<div class="week-bar empty-week">📅 今週のミーティングはありません</div>';
  const parts = items.map(({ s, m }) => {
    const undone = m.tasks.filter(t => !t.done);
    const prep = undone.length
      ? `<b class="warn">${escapeHtml(undone[0].label)}${undone.length > 1 ? ` ほか${undone.length - 1}件` : ''} 未</b>`
      : '<b class="ok">準備OK</b>';
    return `<div class="week-item" data-open="${s.id}" data-open-tab="meetings">` +
      `<span class="week-when">${fmtDT(m.datetime)}</span> ${escapeHtml(s.name)}（${prep}）</div>`;
  });
  return `<div class="week-bar"><div class="week-head">📅 今週のミーティング ${items.length}件</div>${parts.join('')}</div>`;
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

function attrChip(s) {
  if (!s.attribute) return '';
  return `<span class="attr-chip">${escapeHtml(s.attribute)}</span>`;
}

function rowHTML(s) {
  const nm = nextMeetingOf(s);
  const kindIcon = s.kind === 'person' ? '👤' : '🏢';
  const people = (s.people || []).length ? ` · 👥 担当 ${s.people.length}名` : '';
  return `
<div class="row sh-row" data-open="${s.id}" data-open-tab="info">
  <div class="row-main">
    <div class="row-title">${kindIcon} ${escapeHtml(s.name)}<span class="sh-aff">${escapeHtml(s.affiliation || '')}</span></div>
    <div class="row-sub">
      <span class="region-chip rg-${escapeHtml(s.region)}">${REGION_LABEL[s.region] || s.region}</span>
      ${attrChip(s)}
      ${s.reason ? escapeHtml(s.reason) : ''}${people}
    </div>
  </div>
  <div class="next-mt ${nm ? '' : 'none'}">
    ${nm ? `📅 ${fmtDT(nm.datetime)}${prepHTML(nm.tasks)}` : '予定なし'}
  </div>
  <span class="status-badge st-${escapeHtml(s.status)}">${STATUS_LABEL[s.status] || s.status}</span>
  <span class="han-badge han-${escapeHtml(s.han)}">${escapeHtml(s.han || '?')}</span>
  <div class="row-actions" onclick="event.stopPropagation()">
    <button class="btn-icon" data-open="${s.id}" data-open-tab="info">👤 基本情報</button>
    <button class="btn-icon" data-open="${s.id}" data-open-tab="meetings">🗓 ミーティング${s.meetings.length ? `(${s.meetings.length})` : ''}</button>
  </div>
</div>`;
}

/* ── カレンダービュー（月表示） ── */
function calendarHTML(list) {
  const base = new Date();
  base.setDate(1);
  base.setHours(0, 0, 0, 0);
  base.setMonth(base.getMonth() + calOffset);
  const y = base.getFullYear(), mo = base.getMonth();

  const items = [];
  for (const s of list) for (const m of s.meetings) {
    const d = new Date(m.datetime);
    if (!isNaN(d) && d.getFullYear() === y && d.getMonth() === mo) items.push({ s, m, d });
  }
  items.sort((a, b) => a.d - b.d);
  const byDay = {};
  for (const it of items) (byDay[it.d.getDate()] ||= []).push(it);

  const firstDow = (new Date(y, mo, 1).getDay() + 6) % 7;  // 月曜=0
  const daysInMonth = new Date(y, mo + 1, 0).getDate();
  const today = new Date();
  const isThisMonth = today.getFullYear() === y && today.getMonth() === mo;

  let cells = '';
  for (let i = 0; i < firstDow; i++) cells += '<div class="cal-cell blank"></div>';
  for (let day = 1; day <= daysInMonth; day++) {
    const dow = (firstDow + day - 1) % 7;
    const chips = (byDay[day] || []).map(({ s, m, d }) =>
      `<div class="cal-chip" data-open="${s.id}" data-open-tab="meetings" title="${escapeHtml(s.name)}">
        ${String(d.getHours()).padStart(2, '0')}:${String(d.getMinutes()).padStart(2, '0')} ${escapeHtml(s.name)}</div>`).join('');
    cells += `<div class="cal-cell ${isThisMonth && day === today.getDate() ? 'today' : ''} ${dow >= 5 ? 'weekend' : ''}">
      <div class="cal-day">${day}</div>${chips}</div>`;
  }

  // カレンダー下: その月のミーティング一覧
  let monthList = '';
  if (items.length) {
    monthList = `<div class="sched-month-head">この月のミーティング（${items.length}件）</div>` +
      items.map(({ s, m, d }) => schedRowHTML(s, m, d)).join('');
  } else {
    monthList = '<div class="notice" style="margin-top:14px">この月のミーティングはありません。</div>';
  }

  return `
<div class="cal-nav">
  <button class="btn-icon" data-cal="-1">‹ 前月</button>
  <span class="cal-title">${y}年${mo + 1}月</span>
  <button class="btn-icon" data-cal="1">翌月 ›</button>
  ${calOffset !== 0 ? '<button class="btn-icon" data-cal="0">今月へ</button>' : ''}
</div>
<div class="cal-grid">
  ${['月', '火', '水', '木', '金', '土', '日'].map((w, i) =>
    `<div class="cal-dow ${i >= 5 ? 'weekend' : ''}">${w}</div>`).join('')}
  ${cells}
</div>
${monthList}`;
}

function schedRowHTML(s, m, d) {
  const isPast = d < todayStart();
  const time = `${d.getMonth() + 1}/${d.getDate()}(${WEEKDAYS[d.getDay()]}) ` +
    `${String(d.getHours()).padStart(2, '0')}:${String(d.getMinutes()).padStart(2, '0')}`;
  const loc = m.location_type === 'online'
    ? (m.meeting_url
        ? `💻 オンライン <a class="mt-open-url" href="${safeHref(m.meeting_url)}" target="_blank" rel="noopener" onclick="event.stopPropagation()">🔗 開く</a>`
        : '💻 オンライン')
    : `📍 ${escapeHtml(m.location_detail || '対面')}`;
  return `
<div class="sched-row ${isPast ? 'past' : ''}" data-open="${s.id}" data-open-tab="meetings">
  <span class="sched-time">${time}</span>
  <div class="sched-who">${escapeHtml(s.name)}<span class="sh-aff">${escapeHtml(s.affiliation || '')}</span></div>
  <span class="sched-loc">${loc}</span>
  ${isPast ? ((m.minutes || '').trim() ? '<span class="prep ok">📝 議事録あり</span>' : '') : prepHTML(m.tasks)}
  <span class="han-badge han-${escapeHtml(s.han)}">${escapeHtml(s.han || '?')}</span>
</div>`;
}

/* ══ 詳細 / 新規作成モーダル ════════════════════════════════════════ */
function attrSelectHTML(current) {
  const custom = attrCustom || (current && !PRESET_ATTRS.includes(current));
  return `
    <select data-f="attribute_select">
      <option value="" ${!current && !custom ? 'selected' : ''}>（未設定）</option>
      ${PRESET_ATTRS.map(a => `<option value="${a}" ${!custom && current === a ? 'selected' : ''}>${a}</option>`).join('')}
      <option value="__custom" ${custom ? 'selected' : ''}>その他（自由入力）</option>
    </select>
    ${custom ? `<label>属性（自由入力）</label><input data-f="attribute" value="${escapeHtml(current)}" placeholder="例: 現地の卸業者">` : ''}`;
}

function formHTML(s) {
  return `<div class="meta-form">
    <label>名前 *</label><input data-f="name" value="${escapeHtml(s.name || '')}">
    <label>所属・肩書き</label><input data-f="affiliation" value="${escapeHtml(s.affiliation || '')}">
    <label>種別</label>
    <select data-f="kind">
      <option value="org" ${s.kind !== 'person' ? 'selected' : ''}>🏢 団体・組織</option>
      <option value="person" ${s.kind === 'person' ? 'selected' : ''}>👤 個人</option>
    </select>
    <label>属性</label>${attrSelectHTML(s.attribute || '')}
    <label>班</label>
    <select data-f="han">${HANS.map(h =>
      `<option value="${h}" ${s.han === h ? 'selected' : ''}>${h}班</option>`).join('')}</select>
    <label>区分</label>
    <select data-f="region">
      <option value="domestic" ${s.region !== 'philippines' ? 'selected' : ''}>国内（渡航前に会う）</option>
      <option value="philippines" ${s.region === 'philippines' ? 'selected' : ''}>フィリピン（現地で会う）</option>
    </select>
    <label>備考</label><textarea data-f="reason" class="memo" rows="2" placeholder="研究との関連・アプローチ方法など自由に">${escapeHtml(s.reason || '')}</textarea>
    <label>連絡先</label><input data-f="contact" value="${escapeHtml(s.contact || '')}" placeholder="メール / LINE など">
  </div>`;
}

/* 団体（org）のときだけ表示する担当者・主要人物セクション */
function peopleSectionHTML(s) {
  if (s.kind === 'person') return '';
  const people = s.people || [];
  return `
    <div class="sh-section">
      <h4>👥 担当者・主要人物<span class="h4-note">（この団体で窓口になってくれる人など）</span></h4>
      ${people.map((pp, i) => `
        <div class="person-row" data-pidx="${i}">
          <input class="person-name" data-pidx="${i}" value="${escapeHtml(pp.name || '')}" placeholder="名前">
          <input class="person-role" data-pidx="${i}" value="${escapeHtml(pp.role || '')}" placeholder="役割・肩書き">
          <input class="person-contact" data-pidx="${i}" value="${escapeHtml(pp.contact || '')}" placeholder="連絡先">
          <button class="btn-icon danger" data-person-del="${i}" title="削除">✕</button>
        </div>`).join('')}
      <button class="btn-icon" data-act="add-person">＋ 担当者を追加</button>
    </div>`;
}

function openNew() {
  creating = true;
  detailId = null;
  attrCustom = false;
  draft = {
    name: '', affiliation: '', kind: 'org', attribute: '',
    han: hanFilter !== 'all' ? hanFilter : 'A',
    region: regionFilter !== 'all' ? regionFilter : 'domestic',
    reason: '', contact: '',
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

function openDetail(id, tab = 'info') {
  creating = false;
  detailId = id;
  modalTab = tab;
  addingMeeting = false;
  const s = findSh(id);
  attrCustom = !!(s && s.attribute && !PRESET_ATTRS.includes(s.attribute));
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
  const kindIcon = s.kind === 'person' ? '👤' : '🏢';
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
    <div class="detail-title">${kindIcon} ${escapeHtml(s.name)}
      <span class="sh-aff">${escapeHtml(s.affiliation || '')}</span>${attrChip(s)}</div>
    <div class="card-tabs" id="sh-tabs">
      <button class="ctab ${modalTab === 'info' ? 'active' : ''}" data-shtab="info">👤 基本情報</button>
      <button class="ctab ${modalTab === 'meetings' ? 'active' : ''}" data-shtab="meetings">🗓 ミーティング${s.meetings.length ? `（${s.meetings.length}）` : ''}</button>
    </div>
    ${modalTab === 'info' ? infoPaneHTML(s) : meetingsPaneHTML(s)}`;
}

function infoPaneHTML(s) {
  return `
    ${formHTML(s)}
    ${peopleSectionHTML(s)}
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
    </div>`;
}

function meetingsPaneHTML(s) {
  const addForm = addingMeeting
    ? `<div class="meeting-add">
         <input type="datetime-local" id="new-mt-dt" autofocus>
         <button class="btn-primary" data-act="confirm-add-meeting">追加する</button>
         <button class="btn-plain" data-act="cancel-add-meeting">キャンセル</button>
       </div>`
    : `<button class="btn-primary" data-act="show-add-meeting">＋ ミーティングを追加</button>`;

  const cards = s.meetings.length
    ? s.meetings.map(m => meetingCardHTML(m)).join('')
    : '<div class="notice" style="margin-bottom:12px">ミーティングの予定はまだありません。決まったら下のボタンから追加してください。</div>';

  return `<div class="mt-pane">${cards}${addForm}</div>`;
}

function meetingCardHTML(m) {
  const isPast = new Date(m.datetime) < new Date();
  const online = m.location_type === 'online';
  const hasMinutes = (m.minutes || '').trim();
  return `
<div class="meeting-card ${isPast ? 'past' : ''}">
  <div class="mt-row">
    <input type="datetime-local" class="mt-dt" data-mid="${m.id}" value="${escapeHtml((m.datetime || '').slice(0, 16))}">
    <select class="mt-loc" data-mid="${m.id}">
      <option value="in_person" ${online ? '' : 'selected'}>📍 対面</option>
      <option value="online" ${online ? 'selected' : ''}>💻 オンライン</option>
    </select>
    <button class="btn-icon danger mt-del" data-mid="${m.id}" title="このミーティングを削除">🗑</button>
  </div>
  <div class="mt-row">
    ${online
      ? `<input class="mt-text mt-url" data-mid="${m.id}" placeholder="ミーティングURL（Zoom / Meet など）" value="${escapeHtml(m.meeting_url || '')}">
         ${m.meeting_url ? `<a class="mt-open-url" href="${safeHref(m.meeting_url)}" target="_blank" rel="noopener">🔗 開く</a>` : ''}`
      : `<input class="mt-text mt-place" data-mid="${m.id}" placeholder="場所" value="${escapeHtml(m.location_detail || '')}">`}
  </div>
  <div class="mt-guide">✅ ミーティングにあたって準備すべきことがあれば、ここでチェックリスト管理できます</div>
  <div class="mt-tasks">
    ${m.tasks.map(t => `
      <label class="task ${t.done ? 'done' : ''}">
        <input type="checkbox" class="task-done" data-tid="${t.id}" ${t.done ? 'checked' : ''}>
        <span>${escapeHtml(t.label)}</span>
        <button class="task-del" data-tid="${t.id}" title="タスクを削除">✕</button>
      </label>`).join('')}
    <input class="task-new" data-mid="${m.id}" placeholder="＋ 準備タスクを追加（Enterで確定）">
  </div>
  <button class="btn-icon minutes-toggle" data-mid="${m.id}">📝 議事録${hasMinutes ? '（記入あり）' : ''}<span class="minutes-note">ミーティング中のメモも、後からの記入もこちら</span></button>
  <div class="minutes-wrap" ${openMinutes.has(m.id) ? '' : 'hidden'}>
    <div class="mt-guide">話したこと・決まったこと・新たにわかったことなどを自由に記録してください</div>
    <textarea class="minutes-ta" data-mid="${m.id}"></textarea>
  </div>
</div>`;
}

/* 議事録の値はHTML属性経由だと改行等が崩れるので、描画後にJSで流し込む */
function fillMinutes() {
  const s = findSh(detailId);
  if (!s) return;
  modalBox.querySelectorAll('.minutes-ta').forEach(ta => {
    const m = s.meetings.find(x => x.id === ta.dataset.mid);
    if (m && ta.value !== (m.minutes || '')) ta.value = m.minutes || '';
  });
}
const _renderDetail = renderDetail;
renderDetail = function () { _renderDetail(); fillMinutes(); };

/* ══ 保存処理 ═══════════════════════════════════════════════════════ */
const debounces = {};

async function patchStakeholder(id, fields) {
  const fresh = await api('PATCH', `/api/appt/stakeholders/${id}`, fields);
  const i = stakeholders.findIndex(x => x.id === id);
  if (i >= 0) stakeholders[i] = fresh;
  return fresh;
}

/* ══ イベント配線 ═══════════════════════════════════════════════════ */
document.querySelector('main').addEventListener('click', e => {
  const cal = e.target.closest('[data-cal]');
  if (cal) {
    calOffset = cal.dataset.cal === '0' ? 0 : calOffset + Number(cal.dataset.cal);
    render();
    return;
  }
  const opener = e.target.closest('[data-open]');
  if (opener) openDetail(opener.dataset.open, opener.dataset.openTab || 'info');
});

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
  const shtab = e.target.closest('[data-shtab]');
  if (shtab) {
    modalTab = shtab.dataset.shtab;
    addingMeeting = false;
    renderDetail();
    return;
  }
  const act = e.target.closest('[data-act]')?.dataset.act;

  if (act === 'close') { closeModal(); return; }

  if (act === 'create') {
    if (!draft.name.trim()) { showToast('名前を入力してください'); return; }
    const created = await api('POST', '/api/appt/stakeholders', draft);
    creating = false;
    detailId = created.id;
    modalTab = 'info';
    await reload();
    showToast(`✅ ${created.name} さんを追加しました`);
    return;
  }
  if (act === 'delete') {
    const s = findSh(detailId);
    if (!confirm(`「${s?.name || ''}」を削除しますか？\nミーティング・議事録・タスクもすべて消えます。`)) return;
    await api('DELETE', `/api/appt/stakeholders/${detailId}`);
    closeModal();
    await reload();
    showToast('削除しました');
    return;
  }
  if (act === 'show-add-meeting') { addingMeeting = true; renderDetail(); return; }
  if (act === 'cancel-add-meeting') { addingMeeting = false; renderDetail(); return; }
  if (act === 'confirm-add-meeting') {
    const dt = document.getElementById('new-mt-dt').value;
    if (!dt) { showToast('ミーティングの日時を入力してください'); return; }
    await api('POST', `/api/appt/stakeholders/${detailId}/meetings`, { datetime: dt });
    addingMeeting = false;
    await reload();
    showToast('🗓 ミーティングを追加しました（定番の準備タスク3件入り）');
    return;
  }

  if (act === 'add-person') {
    const s = findSh(detailId);
    if (!s) return;
    s.people = [...(s.people || []), { name: '', role: '', contact: '' }];
    await patchStakeholder(detailId, { people: s.people });
    renderDetail();
    // 追加した行の名前欄にフォーカス
    const rows = modalBox.querySelectorAll('.person-row .person-name');
    if (rows.length) rows[rows.length - 1].focus();
    return;
  }
  const personDel = e.target.closest('[data-person-del]');
  if (personDel) {
    const s = findSh(detailId);
    if (!s) return;
    s.people = (s.people || []).filter((_, i) => i !== Number(personDel.dataset.personDel));
    await patchStakeholder(detailId, { people: s.people });
    renderDetail();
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
    if (!confirm('このミーティングを削除しますか？（議事録・タスクも消えます）')) return;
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
  const f = t.dataset.f;

  // 属性: プリセットselect（__custom選択で自由入力欄を出す）
  if (f === 'attribute_select') {
    const v = t.value;
    attrCustom = (v === '__custom');
    const newAttr = attrCustom ? '' : v;  // 自由入力に切替時はいったん空に
    if (creating) {
      draft.attribute = newAttr;
      renderCreate();
    } else {
      const s = findSh(detailId);
      if (s) s.attribute = newAttr;
      await patchStakeholder(detailId, { attribute: newAttr });
      render();
      renderDetail();
    }
    if (attrCustom) {
      const inp = modalBox.querySelector('input[data-f="attribute"]');
      if (inp) inp.focus();
    }
    return;
  }

  if (f && t.tagName === 'SELECT') {
    if (creating) {
      draft[f] = t.value;
      return;
    }
    await patchStakeholder(detailId, { [f]: t.value });
    render();
    if (f === 'kind') renderDetail();  // 団体↔個人で担当者セクションの表示が変わる
    return;
  }
  if (t.id === 'st-ovr') {
    await patchStakeholder(detailId, { status_override: t.value });
    render();
    renderDetail();
    return;
  }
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
  if (f && f !== 'attribute_select' && t.tagName !== 'SELECT') {
    if (creating) { draft[f] = t.value; return; }
    const s = findSh(detailId);
    if (s) s[f] = t.value;
    const id = detailId;
    debounces[`sh:${id}:${f}`] ||= debounce(async () => {
      await patchStakeholder(id, { [f]: findSh(id)?.[f] ?? '' });
      render();
    }, 600);
    debounces[`sh:${id}:${f}`]();
    return;
  }
  // 団体の担当者フィールド
  const personField = ['person-name', 'person-role', 'person-contact']
    .find(c => t.classList.contains(c));
  if (personField) {
    const idx = Number(t.dataset.pidx);
    const key = personField.replace('person-', '');
    const s = findSh(detailId);
    if (s && s.people[idx]) s.people[idx][key] = t.value;
    const id = detailId;
    debounces[`ppl:${id}`] ||= debounce(async () => {
      await patchStakeholder(id, { people: findSh(id)?.people ?? [] });
      render();
    }, 600);
    debounces[`ppl:${id}`]();
    return;
  }
  if (t.classList.contains('mt-url') || t.classList.contains('mt-place')) {
    const mid = t.dataset.mid;
    const field = t.classList.contains('mt-url') ? 'meeting_url' : 'location_detail';
    const s = findSh(detailId);
    const m = s?.meetings.find(x => x.id === mid);
    if (m) m[field] = t.value;
    debounces[`mt:${mid}:${field}`] ||= debounce(async () => {
      await api('PATCH', `/api/appt/meetings/${mid}`, { [field]: m ? m[field] : t.value });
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

document.addEventListener('keydown', e => {
  if (e.key === 'Escape' && !modalEl.hidden) closeModal();
});

/* ══ 起動 ═══════════════════════════════════════════════════════════ */
// deep link: ?view=schedule でカレンダービュー、?sh=<id> で詳細を直接開く
const _qs = new URLSearchParams(location.search);
if (_qs.get('view') === 'schedule') view = 'schedule';
reload().then(() => {
  const sh = _qs.get('sh');
  if (sh && findSh(sh)) openDetail(sh, _qs.get('tab') === 'meetings' ? 'meetings' : 'info');
});
