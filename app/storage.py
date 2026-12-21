"""SQLite persistence (stdlib only). One file, zero setup.

Swap DB_PATH to a mounted volume in production, or replace this module with
Postgres later; the API layer only calls the functions below.
"""
from __future__ import annotations

from typing import Optional

import json
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone

from . import config

SCHEMA = """
CREATE TABLE IF NOT EXISTS screenings (
    id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    description TEXT NOT NULL,
    config_json TEXT NOT NULL,
    errors_json TEXT NOT NULL DEFAULT '[]',
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS candidates (
    id TEXT PRIMARY KEY,
    screening_id TEXT NOT NULL REFERENCES screenings(id) ON DELETE CASCADE,
    position INTEGER NOT NULL,
    result_json TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending'
);
CREATE INDEX IF NOT EXISTS idx_candidates_screening ON candidates(screening_id);
"""


@contextmanager
def connect():
    config.DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(config.DB_PATH, timeout=10)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init_db() -> None:
    with connect() as conn:
        conn.executescript(SCHEMA)


def save_screening(title: str, description: str, cfg: dict, results: list[dict], errors: list[dict]) -> str:
    sid = uuid.uuid4().hex[:12]
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    with connect() as conn:
        conn.execute(
            "INSERT INTO screenings (id, title, description, config_json, errors_json, created_at) VALUES (?,?,?,?,?,?)",
            (sid, title, description, json.dumps(cfg), json.dumps(errors), now),
        )
        for pos, r in enumerate(results):
            cid = uuid.uuid4().hex[:12]
            r["id"] = cid
            conn.execute(
                "INSERT INTO candidates (id, screening_id, position, result_json, status) VALUES (?,?,?,?,?)",
                (cid, sid, pos, json.dumps(r), r.get("status", "pending")),
            )
    return sid


def list_screenings(limit: int = 50) -> list[dict]:
    with connect() as conn:
        rows = conn.execute(
            """SELECT s.id, s.title, s.created_at, COUNT(c.id) AS candidates,
                      MAX(json_extract(c.result_json, '$.score')) AS top_score
               FROM screenings s LEFT JOIN candidates c ON c.screening_id = s.id
               GROUP BY s.id ORDER BY s.created_at DESC LIMIT ?""",
            (limit,),
        ).fetchall()
    return [dict(r) for r in rows]


def get_screening(sid: str) -> Optional[dict]:
    with connect() as conn:
        s = conn.execute("SELECT * FROM screenings WHERE id = ?", (sid,)).fetchone()
        if not s:
            return None
        rows = conn.execute(
            "SELECT id, result_json, status FROM candidates WHERE screening_id = ? ORDER BY position", (sid,)
        ).fetchall()
    candidates = []
    for row in rows:
        r = json.loads(row["result_json"])
        r["id"], r["status"] = row["id"], row["status"]
        candidates.append(r)
    return {
        "id": s["id"],
        "title": s["title"],
        "description": s["description"],
        "config": json.loads(s["config_json"]),
        "errors": json.loads(s["errors_json"]),
        "created_at": s["created_at"],
        "candidates": candidates,
    }


def set_status(sid: str, cid: str, status: str) -> bool:
    with connect() as conn:
        cur = conn.execute(
            "UPDATE candidates SET status = ? WHERE id = ? AND screening_id = ?", (status, cid, sid)
        )
        return cur.rowcount > 0


def delete_screening(sid: str) -> bool:
    with connect() as conn:
        return conn.execute("DELETE FROM screenings WHERE id = ?", (sid,)).rowcount > 0
