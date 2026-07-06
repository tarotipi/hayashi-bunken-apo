"""アポ管理: ステークホルダー・面談・準備タスク・接点イベントのストレージ

db.py と同じ papers.db ファイル（DATA_DIR配下）に新テーブルを追加する。
規模が小さい（数十件）ため、papers.py のような light/full 分割はせず、
一覧取得は常にネスト構造をまるごと返す。
"""

import datetime
import json
import sqlite3
import uuid

from db import DB_FILE

_SCHEMA = """
CREATE TABLE IF NOT EXISTS stakeholders (
  id             TEXT PRIMARY KEY,
  han            TEXT NOT NULL DEFAULT '',
  name           TEXT NOT NULL DEFAULT '',
  affiliation    TEXT DEFAULT '',
  kind           TEXT NOT NULL DEFAULT 'org',         -- org（団体・組織） | person（個人）
  attribute      TEXT DEFAULT '',                     -- 属性（学術関係者/NGO・NPO/企業/... 自由記述も可）
  region         TEXT NOT NULL DEFAULT 'domestic',   -- domestic | philippines
  approach       TEXT NOT NULL DEFAULT 'direct',      -- (未使用・廃止) direct | referral
  referrer       TEXT DEFAULT '',                     -- (未使用・廃止)
  reason         TEXT DEFAULT '',                     -- 備考
  contact        TEXT DEFAULT '',
  people         TEXT NOT NULL DEFAULT '[]',          -- 団体の担当者・主要人物 [{name, role, contact}]
  status_override TEXT,                               -- NULL=自動判定
  added_at       TEXT
);

CREATE TABLE IF NOT EXISTS contact_events (
  id             TEXT PRIMARY KEY,
  stakeholder_id TEXT NOT NULL,
  type           TEXT NOT NULL,   -- emailed | referral_asked | met
  event_date     TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS meetings (
  id             TEXT PRIMARY KEY,
  stakeholder_id TEXT NOT NULL,
  datetime       TEXT NOT NULL,
  location_type  TEXT NOT NULL DEFAULT 'in_person',  -- in_person | online
  location_detail TEXT DEFAULT '',
  meeting_url    TEXT DEFAULT '',
  minutes        TEXT DEFAULT '',
  added_at       TEXT
);

CREATE TABLE IF NOT EXISTS prep_tasks (
  id         TEXT PRIMARY KEY,
  meeting_id TEXT NOT NULL,
  label      TEXT NOT NULL,
  done       INTEGER NOT NULL DEFAULT 0,
  sort_order INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS shared_links (
  id       TEXT PRIMARY KEY,
  han      TEXT NOT NULL DEFAULT '',
  label    TEXT NOT NULL DEFAULT '',
  url      TEXT NOT NULL DEFAULT '',
  added_at TEXT
);
"""

DEFAULT_PREP_TASKS = ["質問事項を決定する", "資料を送る", "日程を確定する"]

# 旧スキーマからの追加列
_MIGRATIONS = {
    "kind":      "ALTER TABLE stakeholders ADD COLUMN kind TEXT NOT NULL DEFAULT 'org'",
    "attribute": "ALTER TABLE stakeholders ADD COLUMN attribute TEXT DEFAULT ''",
    "people":    "ALTER TABLE stakeholders ADD COLUMN people TEXT NOT NULL DEFAULT '[]'",
}


def _connect():
    con = sqlite3.connect(DB_FILE)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA journal_mode=WAL")
    return con


def init():
    with _connect() as con:
        con.executescript(_SCHEMA)
        cols = {r["name"] for r in con.execute("PRAGMA table_info(stakeholders)")}
        for col, ddl in _MIGRATIONS.items():
            if col not in cols:
                con.execute(ddl)
                print(f"→ DB移行: stakeholders.{col} 列を追加しました")


def _now_iso():
    return datetime.datetime.now().isoformat()


def _new_id():
    return str(uuid.uuid4())


# ── ステータス自動判定 ──────────────────────────────────────────────────
def compute_status(stakeholder_row: dict, meetings: list, events: list) -> str:
    """status_overrideがあれば最優先。無ければ事実から自動判定。

    met判定は「面談日時が過去」のみ。議事録の有無は判定に使わない
    （未来の面談に事前メモを書いただけで面談済みになる誤判定を防ぐ）。
    """
    if stakeholder_row.get("status_override"):
        return stakeholder_row["status_override"]

    now = datetime.datetime.now().isoformat()
    if any(m["datetime"] < now for m in meetings):
        return "met"
    if any(m["datetime"] >= now for m in meetings):
        return "confirmed"
    if events:
        return "contacting"
    return "not_started"


def _next_meeting(meetings: list):
    now = datetime.datetime.now().isoformat()
    future = sorted((m for m in meetings if m["datetime"] >= now), key=lambda m: m["datetime"])
    return future[0] if future else None


# ── ステークホルダー ─────────────────────────────────────────────────────
def _stakeholder_dict(row, meetings, events):
    d = dict(row)
    d["people"] = json.loads(d.get("people") or "[]")
    d["status"] = compute_status(d, meetings, events)
    d["meetings"] = meetings
    d["events"] = events
    nm = _next_meeting(meetings)
    d["next_meeting_at"] = nm["datetime"] if nm else None
    d["prep_remaining"] = sum(1 for t in (nm["tasks"] if nm else []) if not t["done"]) if nm else 0
    return d


def list_stakeholders():
    with _connect() as con:
        rows = [dict(r) for r in con.execute(
            "SELECT * FROM stakeholders ORDER BY added_at").fetchall()]
        meetings_by_sh = {}
        for m in con.execute("SELECT * FROM meetings ORDER BY datetime").fetchall():
            m = dict(m)
            m["tasks"] = [dict(t) for t in con.execute(
                "SELECT * FROM prep_tasks WHERE meeting_id=? ORDER BY sort_order", (m["id"],)
            ).fetchall()]
            for t in m["tasks"]:
                t["done"] = bool(t["done"])
            meetings_by_sh.setdefault(m["stakeholder_id"], []).append(m)
        events_by_sh = {}
        for e in con.execute("SELECT * FROM contact_events ORDER BY event_date").fetchall():
            events_by_sh.setdefault(e["stakeholder_id"], []).append(dict(e))
    return [_stakeholder_dict(r, meetings_by_sh.get(r["id"], []), events_by_sh.get(r["id"], []))
            for r in rows]


def get_stakeholder(sid):
    for s in list_stakeholders():
        if s["id"] == sid:
            return s
    return None


def insert_stakeholder(fields: dict) -> str:
    sid = _new_id()
    with _connect() as con:
        con.execute(
            "INSERT INTO stakeholders (id, han, name, affiliation, kind, attribute, region,"
            " approach, referrer, reason, contact, added_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
            (sid, fields.get("han", ""), fields.get("name", ""), fields.get("affiliation", ""),
             fields.get("kind", "org"), fields.get("attribute", ""),
             fields.get("region", "domestic"), fields.get("approach", "direct"),
             fields.get("referrer", ""), fields.get("reason", ""), fields.get("contact", ""),
             _now_iso()),
        )
    return sid


_STAKEHOLDER_FIELDS = ("han", "name", "affiliation", "kind", "attribute", "region",
                       "reason", "contact", "status_override")


def update_stakeholder(sid, **fields):
    cols, vals = [], []
    for k, v in fields.items():
        if k in _STAKEHOLDER_FIELDS:
            cols.append(f"{k}=?")
            vals.append(v)
        elif k == "people" and isinstance(v, list):
            cols.append("people=?")
            vals.append(json.dumps(v, ensure_ascii=False))
    if not cols:
        return
    vals.append(sid)
    with _connect() as con:
        con.execute(f"UPDATE stakeholders SET {', '.join(cols)} WHERE id=?", vals)


def delete_stakeholder(sid):
    with _connect() as con:
        meeting_ids = [r["id"] for r in con.execute(
            "SELECT id FROM meetings WHERE stakeholder_id=?", (sid,)).fetchall()]
        for mid in meeting_ids:
            con.execute("DELETE FROM prep_tasks WHERE meeting_id=?", (mid,))
        con.execute("DELETE FROM meetings WHERE stakeholder_id=?", (sid,))
        con.execute("DELETE FROM contact_events WHERE stakeholder_id=?", (sid,))
        con.execute("DELETE FROM stakeholders WHERE id=?", (sid,))


# ── 接点イベント ─────────────────────────────────────────────────────────
def insert_event(sid, type_: str, event_date: str) -> str:
    eid = _new_id()
    with _connect() as con:
        con.execute("INSERT INTO contact_events (id, stakeholder_id, type, event_date)"
                    " VALUES (?,?,?,?)", (eid, sid, type_, event_date))
    return eid


def delete_event(eid):
    with _connect() as con:
        con.execute("DELETE FROM contact_events WHERE id=?", (eid,))


# ── 面談 ─────────────────────────────────────────────────────────────────
def insert_meeting(sid, fields: dict) -> str:
    mid = _new_id()
    with _connect() as con:
        con.execute(
            "INSERT INTO meetings (id, stakeholder_id, datetime, location_type,"
            " location_detail, meeting_url, minutes, added_at) VALUES (?,?,?,?,?,?,?,?)",
            (mid, sid, fields.get("datetime", ""), fields.get("location_type", "in_person"),
             fields.get("location_detail", ""), fields.get("meeting_url", ""),
             fields.get("minutes", ""), _now_iso()),
        )
        for i, label in enumerate(DEFAULT_PREP_TASKS):
            con.execute("INSERT INTO prep_tasks (id, meeting_id, label, done, sort_order)"
                        " VALUES (?,?,?,0,?)", (_new_id(), mid, label, i))
    return mid


_MEETING_FIELDS = ("datetime", "location_type", "location_detail", "meeting_url", "minutes")


def update_meeting(mid, **fields):
    cols, vals = [], []
    for k, v in fields.items():
        if k in _MEETING_FIELDS:
            cols.append(f"{k}=?")
            vals.append(v)
    if not cols:
        return
    vals.append(mid)
    with _connect() as con:
        con.execute(f"UPDATE meetings SET {', '.join(cols)} WHERE id=?", vals)


def delete_meeting(mid):
    with _connect() as con:
        con.execute("DELETE FROM prep_tasks WHERE meeting_id=?", (mid,))
        con.execute("DELETE FROM meetings WHERE id=?", (mid,))


# ── 準備タスク ───────────────────────────────────────────────────────────
def insert_task(mid, label: str) -> str:
    tid = _new_id()
    with _connect() as con:
        n = con.execute("SELECT COUNT(*) FROM prep_tasks WHERE meeting_id=?", (mid,)).fetchone()[0]
        con.execute("INSERT INTO prep_tasks (id, meeting_id, label, done, sort_order)"
                    " VALUES (?,?,?,0,?)", (tid, mid, label, n))
    return tid


# ── 班の共有リンク（Googleドキュメント等） ──────────────────────────────
def list_links():
    with _connect() as con:
        rows = con.execute("SELECT * FROM shared_links ORDER BY han, added_at").fetchall()
    return [dict(r) for r in rows]


def insert_link(han: str, label: str, url: str) -> str:
    lid = _new_id()
    with _connect() as con:
        con.execute("INSERT INTO shared_links (id, han, label, url, added_at) VALUES (?,?,?,?,?)",
                    (lid, han, label, url, _now_iso()))
    return lid


def update_link(lid, **fields):
    cols, vals = [], []
    for k in ("han", "label", "url"):
        if k in fields and fields[k] is not None:
            cols.append(f"{k}=?")
            vals.append(fields[k])
    if not cols:
        return
    vals.append(lid)
    with _connect() as con:
        con.execute(f"UPDATE shared_links SET {', '.join(cols)} WHERE id=?", vals)


def delete_link(lid):
    with _connect() as con:
        con.execute("DELETE FROM shared_links WHERE id=?", (lid,))


def update_task(tid, **fields):
    cols, vals = [], []
    if "label" in fields:
        cols.append("label=?"); vals.append(fields["label"])
    if "done" in fields:
        cols.append("done=?"); vals.append(int(bool(fields["done"])))
    if not cols:
        return
    vals.append(tid)
    with _connect() as con:
        con.execute(f"UPDATE prep_tasks SET {', '.join(cols)} WHERE id=?", vals)


def delete_task(tid):
    with _connect() as con:
        con.execute("DELETE FROM prep_tasks WHERE id=?", (tid,))
