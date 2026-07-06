"""SQLiteストレージ + ファイル置き場

- DATA_DIR 環境変数（デフォルト: このファイルのdir）配下に papers.db / files/ / thumbs/ を置く。
  Railwayデプロイ時はボリュームをマウントして DATA_DIR を向ける。
- papers.json（旧Flask版）から初回起動時に自動移行する。
- meta / analysis / notes はネストが深くスキーマも流動的なのでJSON TEXTカラムに格納。
- ゴミ箱: deleted_at が NULL なら通常、値があればゴミ箱行き。
"""

import datetime
import json
import os
import sqlite3
from pathlib import Path

DATA_DIR = Path(os.environ.get("DATA_DIR", Path(__file__).parent))
DB_FILE = DATA_DIR / "papers.db"
FILES_DIR = DATA_DIR / "files"    # アップロードされた元PDF
THUMBS_DIR = DATA_DIR / "thumbs"  # 1ページ目サムネイル
LEGACY_JSON = Path(__file__).parent / "papers.json"

for _d in (DATA_DIR, FILES_DIR, THUMBS_DIR):
    _d.mkdir(parents=True, exist_ok=True)

_SCHEMA = """
CREATE TABLE IF NOT EXISTS papers (
  id         TEXT PRIMARY KEY,
  han        TEXT NOT NULL DEFAULT '',
  meta       TEXT NOT NULL DEFAULT '{}',
  analysis   TEXT NOT NULL DEFAULT '{}',
  intext     TEXT DEFAULT '',
  intext_sub TEXT DEFAULT '',
  reference  TEXT DEFAULT '',
  reference_url TEXT DEFAULT '',
  memo       TEXT DEFAULT '',
  notes      TEXT NOT NULL DEFAULT '{}',
  tags       TEXT NOT NULL DEFAULT '[]',
  status     TEXT DEFAULT 'done',
  has_pdf    INTEGER NOT NULL DEFAULT 0,
  deleted_at TEXT,
  added_at   TEXT
);
"""

# 旧スキーマからの追加列（PRAGMAで確認してALTER）
_MIGRATIONS = {
    "notes":      "ALTER TABLE papers ADD COLUMN notes TEXT NOT NULL DEFAULT '{}'",
    "has_pdf":    "ALTER TABLE papers ADD COLUMN has_pdf INTEGER NOT NULL DEFAULT 0",
    "deleted_at": "ALTER TABLE papers ADD COLUMN deleted_at TEXT",
    "tags":       "ALTER TABLE papers ADD COLUMN tags TEXT NOT NULL DEFAULT '[]'",
    "intext_sub":    "ALTER TABLE papers ADD COLUMN intext_sub TEXT DEFAULT ''",
    "reference_url": "ALTER TABLE papers ADD COLUMN reference_url TEXT DEFAULT ''",
}


def pdf_path(pid: str) -> Path:
    return FILES_DIR / f"{pid}.pdf"


def thumb_path(pid: str) -> Path:
    return THUMBS_DIR / f"{pid}.png"


def _connect():
    con = sqlite3.connect(DB_FILE)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA journal_mode=WAL")
    return con


def init():
    """テーブル作成＋列マイグレーション＋papers.jsonからの自動移行（初回のみ）"""
    with _connect() as con:
        con.execute(_SCHEMA)
        cols = {r["name"] for r in con.execute("PRAGMA table_info(papers)")}
        for col, ddl in _MIGRATIONS.items():
            if col not in cols:
                con.execute(ddl)
                print(f"→ DB移行: {col} 列を追加しました")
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
    """旧papers.jsonと同一のキー構造（+ analysis, notes, status, has_pdf, deleted_at）"""
    return {
        "id":         row["id"],
        "han":        row["han"],
        "meta":       json.loads(row["meta"]),
        "analysis":   json.loads(row["analysis"]),
        "intext":     row["intext"],
        "intext_sub": row["intext_sub"] or "",
        "reference":  row["reference"],
        "reference_url": row["reference_url"] or "",
        "memo":       row["memo"],
        "notes":      json.loads(row["notes"] or "{}"),
        "tags":       json.loads(row["tags"] or "[]"),
        "status":     row["status"],
        "has_pdf":    bool(row["has_pdf"]),
        "deleted_at": row["deleted_at"],
        "added_at":   row["added_at"],
    }


def list_papers(trashed: bool = False):
    cond = "deleted_at IS NOT NULL" if trashed else "deleted_at IS NULL"
    with _connect() as con:
        rows = con.execute(f"SELECT * FROM papers WHERE {cond} ORDER BY added_at").fetchall()
    return [_to_dict(r) for r in rows]


def get_paper(pid):
    with _connect() as con:
        row = con.execute("SELECT * FROM papers WHERE id=?", (pid,)).fetchone()
    return _to_dict(row) if row else None


def insert_paper(p):
    with _connect() as con:
        con.execute(
            "INSERT INTO papers (id, han, meta, analysis, intext, intext_sub, reference,"
            " reference_url, memo, notes, tags, status, has_pdf, added_at)"
            " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (p["id"], p["han"], json.dumps(p["meta"], ensure_ascii=False),
             json.dumps(p.get("analysis") or {}, ensure_ascii=False),
             p["intext"], p.get("intext_sub", ""), p["reference"],
             p.get("reference_url", ""), p.get("memo", ""),
             json.dumps(p.get("notes") or {}, ensure_ascii=False),
             json.dumps(p.get("tags") or [], ensure_ascii=False),
             p.get("status", "done"), int(p.get("has_pdf", False)), p["added_at"]),
        )


def update_paper(pid, **fields):
    """指定フィールドのみ更新。dict/list値はJSONにして保存"""
    cols, vals = [], []
    for k, v in fields.items():
        cols.append(f"{k}=?")
        vals.append(json.dumps(v, ensure_ascii=False) if isinstance(v, (dict, list)) else v)
    vals.append(pid)
    with _connect() as con:
        con.execute(f"UPDATE papers SET {', '.join(cols)} WHERE id=?", vals)


def set_trashed(pid, trashed: bool):
    update_paper(pid, deleted_at=datetime.datetime.now().isoformat() if trashed else None)


def delete_paper(pid):
    """完全削除（PDF・サムネイルも消す）"""
    with _connect() as con:
        con.execute("DELETE FROM papers WHERE id=?", (pid,))
    pdf_path(pid).unlink(missing_ok=True)
    thumb_path(pid).unlink(missing_ok=True)
