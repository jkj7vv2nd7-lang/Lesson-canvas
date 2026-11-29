"""校内共有ライブラリ: SQLite(WALモード)で同時書き込み安全化＋旧library.json自動移行。"""

from __future__ import annotations

import json
import sqlite3
import sys
import threading
import time
from pathlib import Path


def _base_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent


DATA_DIR = _base_dir() / "data"
DB_PATH = DATA_DIR / "library.db"
LEGACY_JSON_PATH = DATA_DIR / "library.json"
_LOCK = threading.Lock()


def _connect() -> sqlite3.Connection:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(DB_PATH), timeout=15.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS lessons (
            id TEXT PRIMARY KEY,
            teacher TEXT NOT NULL,
            grade TEXT DEFAULT '',
            subject TEXT DEFAULT '',
            unit TEXT DEFAULT '',
            title TEXT NOT NULL,
            body_md TEXT NOT NULL,
            created_at INTEGER NOT NULL
        )
        """
    )
    conn.commit()
    return conn


def _migrate_legacy_json(conn: sqlite3.Connection) -> None:
    if not LEGACY_JSON_PATH.exists():
        return
    try:
        items = json.loads(LEGACY_JSON_PATH.read_text(encoding="utf-8"))
        for idx, e in enumerate(items):
            eid = str(e.get("id") or int(time.time() * 1000) + idx)
            conn.execute(
                """
                INSERT OR IGNORE INTO lessons (id, teacher, grade, subject, unit, title, body_md, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    eid,
                    e.get("teacher", ""),
                    e.get("grade", ""),
                    e.get("subject", ""),
                    e.get("unit", ""),
                    e.get("title", ""),
                    e.get("body_md", ""),
                    int(time.time()) - idx,
                ),
            )
        conn.commit()
        LEGACY_JSON_PATH.rename(DATA_DIR / "library.json.migrated")
    except Exception:
        pass


def add_entry(teacher: str, grade: str, subject: str, unit: str, title: str, body_md: str) -> dict:
    eid = str(int(time.time() * 1000))
    now = int(time.time())
    with _LOCK:
        conn = _connect()
        try:
            _migrate_legacy_json(conn)
            conn.execute(
                """
                INSERT INTO lessons (id, teacher, grade, subject, unit, title, body_md, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (eid, teacher, grade, subject, unit, title, body_md, now),
            )
            conn.commit()
        finally:
            conn.close()
    return {
        "id": eid, "teacher": teacher, "grade": grade,
        "subject": subject, "unit": unit, "title": title, "body_md": body_md,
    }


def delete_entry(entry_id: str) -> bool:
    with _LOCK:
        conn = _connect()
        try:
            cur = conn.execute("DELETE FROM lessons WHERE id = ?", (entry_id,))
            conn.commit()
            return cur.rowcount > 0
        finally:
            conn.close()


def list_entries(grade: str = "", subject: str = "", q: str = "") -> list[dict]:
    with _LOCK:
        conn = _connect()
        try:
            _migrate_legacy_json(conn)
            sql = "SELECT id, teacher, grade, subject, unit, title, body_md FROM lessons WHERE 1=1"
            params: list[str] = []
            if grade and grade != "すべて":
                sql += " AND grade = ?"
                params.append(grade)
            if subject and subject != "すべて":
                sql += " AND subject = ?"
                params.append(subject)
            if q:
                sql += " AND (title LIKE ? OR body_md LIKE ? OR unit LIKE ?)"
                like = f"%{q}%"
                params.extend([like, like, like])
            sql += " ORDER BY created_at DESC LIMIT 50"
            rows = conn.execute(sql, params).fetchall()
            return [dict(r) for r in rows]
        finally:
            conn.close()
