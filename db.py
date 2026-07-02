"""SQLiteストレージ

papers.json（旧Flask版）から初回起動時に自動移行する。
meta / analysis はネストが深くスキーマも流動的なのでJSON TEXTカラムに格納。
"""

import json
import sqlite3
from pathlib import Path

DB_FILE = Path(__file__).parent / "papers.db"
LEGACY_JSON = Path(__file__).parent / "papers.json"

_SCHEMA = """
CREATE TABLE IF NOT EXISTS papers (
  id        TEXT PRIMARY KEY,
  han       TEXT NOT NULL DEFAULT '',
  meta      TEXT NOT NULL DEFAULT '{}',
  analysis  TEXT NOT NULL DEFAULT '{}',
  intext    TEXT DEFAULT '',
  reference TEXT DEFAULT '',
  memo      TEXT DEFAULT '',
  status    TEXT DEFAULT 'done',
  added_at  TEXT
);
"""


def _connect():
    con = sqlite3.connect(DB_FILE)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA journal_mode=WAL")
    return con


def init():
    """テーブル作成＋papers.jsonからの自動移行（初回のみ）"""
    with _connect() as con:
        con.execute(_SCHEMA)
        empty = con.execute("SELECT COUNT(*) FROM papers").fetchone()[0] == 0
        if empty and LEGACY_JSON.exists():
            legacy = json.loads(LEGACY_JSON.read_text("utf-8"))
            for p in legacy:
                con.execute(
                    "INSERT OR IGNORE INTO papers (id, han, meta, analysis, intext, reference, memo, status, added_at)"
                    " VALUES (?,?,?,?,?,?,?,?,?)",
                    (p["id"], p.get("han", ""), json.dumps(p.get("meta") or {}, ensure_ascii=False),
                     json.dumps(p.get("analysis") or {}, ensure_ascii=False),
                     p.get("intext", ""), p.get("reference", ""), p.get("memo", ""),
                     "done", p.get("added_at", "")),
                )
            print(f"→ papers.json から {len(legacy)}件を papers.db に移行しました")


def _to_dict(row):
    """旧papers.jsonと同一のキー構造（+ analysis, status）で返す"""
    return {
        "id":        row["id"],
        "han":       row["han"],
        "meta":      json.loads(row["meta"]),
        "analysis":  json.loads(row["analysis"]),
        "intext":    row["intext"],
        "reference": row["reference"],
        "memo":      row["memo"],
        "status":    row["status"],
        "added_at":  row["added_at"],
    }


def list_papers():
    with _connect() as con:
        rows = con.execute("SELECT * FROM papers ORDER BY added_at").fetchall()
    return [_to_dict(r) for r in rows]


def get_paper(pid):
    with _connect() as con:
        row = con.execute("SELECT * FROM papers WHERE id=?", (pid,)).fetchone()
    return _to_dict(row) if row else None


def insert_paper(p):
    with _connect() as con:
        con.execute(
            "INSERT INTO papers (id, han, meta, analysis, intext, reference, memo, status, added_at)"
            " VALUES (?,?,?,?,?,?,?,?,?)",
            (p["id"], p["han"], json.dumps(p["meta"], ensure_ascii=False),
             json.dumps(p.get("analysis") or {}, ensure_ascii=False),
             p["intext"], p["reference"], p.get("memo", ""),
             p.get("status", "done"), p["added_at"]),
        )


def update_paper(pid, **fields):
    """指定フィールドのみ更新。dict値はJSONにして保存"""
    cols, vals = [], []
    for k, v in fields.items():
        cols.append(f"{k}=?")
        vals.append(json.dumps(v, ensure_ascii=False) if isinstance(v, (dict, list)) else v)
    vals.append(pid)
    with _connect() as con:
        con.execute(f"UPDATE papers SET {', '.join(cols)} WHERE id=?", vals)


def delete_paper(pid):
    with _connect() as con:
        con.execute("DELETE FROM papers WHERE id=?", (pid,))
