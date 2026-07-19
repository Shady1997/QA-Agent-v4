"""
memory/store.py (v6) — full conversation memory backed by SQLite.

Persists, across process restarts:
  • sessions          — each chat session
  • messages          — every user/agent turn (role, text, story_key, ts)
  • decisions         — every approval outcome (generated/approved/rejected,
                        xray_keys) so "what did I approve for QA-123?" is answerable
  • pending_reviews   — a paused review run's checkpoint thread, so an
                        interrupted approval can be resumed later

Design: retrieve-don't-flood. History is stored as structured rows and pulled
on demand (recent turns, prior decisions for a story), rather than dumping raw
transcript into every LLM prompt — important for small local models.

Single file, no server. Location: env QA_MEMORY_DB (default app/memory/qa_memory.db).
"""
from __future__ import annotations

import os
import json
import sqlite3
import threading
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

_DB_PATH = os.getenv("QA_MEMORY_DB", "app/memory/qa_memory.db")
_LOCK = threading.Lock()


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _connect() -> sqlite3.Connection:
    os.makedirs(os.path.dirname(_DB_PATH) or ".", exist_ok=True)
    conn = sqlite3.connect(_DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


class MemoryStore:
    """Thread-safe-ish SQLite conversation store (single connection + lock)."""

    def __init__(self, path: Optional[str] = None) -> None:
        global _DB_PATH
        if path:
            _DB_PATH = path
        self.conn = _connect()
        self._init_schema()

    def _init_schema(self) -> None:
        with _LOCK:
            self.conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS sessions (
                    id            TEXT PRIMARY KEY,
                    title         TEXT,
                    started_at    TEXT,
                    last_active_at TEXT
                );
                CREATE TABLE IF NOT EXISTS messages (
                    id         INTEGER PRIMARY KEY AUTOINCREMENT,
                    session_id TEXT,
                    role       TEXT,          -- 'user' | 'agent' | 'system'
                    text       TEXT,
                    story_key  TEXT,
                    meta       TEXT,          -- JSON
                    ts         TEXT
                );
                CREATE TABLE IF NOT EXISTS decisions (
                    id          INTEGER PRIMARY KEY AUTOINCREMENT,
                    session_id  TEXT,
                    story_key   TEXT,
                    generated   INTEGER,
                    approved    INTEGER,
                    rejected    INTEGER,
                    xray_keys   TEXT,         -- JSON list
                    comment     TEXT,
                    ts          TEXT
                );
                CREATE TABLE IF NOT EXISTS pending_reviews (
                    thread_id   TEXT PRIMARY KEY,
                    session_id  TEXT,
                    story_key   TEXT,
                    status      TEXT,         -- 'pending' | 'resolved'
                    created_at  TEXT
                );
                CREATE TABLE IF NOT EXISTS examples (
                    id          INTEGER PRIMARY KEY AUTOINCREMENT,
                    session_id  TEXT,
                    story_key   TEXT,
                    label       TEXT,         -- 'approved' | 'rejected'
                    title       TEXT,
                    body        TEXT,         -- JSON of the full test case
                    ts          TEXT
                );
                CREATE INDEX IF NOT EXISTS idx_msg_session ON messages(session_id);
                CREATE INDEX IF NOT EXISTS idx_dec_story  ON decisions(story_key);
                CREATE INDEX IF NOT EXISTS idx_ex_label   ON examples(label);
                """
            )
            self.conn.commit()

    # ---------------- sessions ----------------

    def new_session(self, title: str = "") -> str:
        sid = datetime.now(timezone.utc).strftime("sess_%Y%m%d_%H%M%S")
        with _LOCK:
            self.conn.execute(
                "INSERT OR REPLACE INTO sessions(id,title,started_at,last_active_at) VALUES(?,?,?,?)",
                (sid, title or f"Session {sid}", _now(), _now()),
            )
            self.conn.commit()
        return sid

    def touch_session(self, sid: str) -> None:
        with _LOCK:
            self.conn.execute("UPDATE sessions SET last_active_at=? WHERE id=?", (_now(), sid))
            self.conn.commit()

    def list_sessions(self, limit: int = 20) -> List[Dict[str, Any]]:
        cur = self.conn.execute(
            "SELECT s.*, "
            "(SELECT COUNT(*) FROM messages m WHERE m.session_id=s.id) AS msgs "
            "FROM sessions s ORDER BY last_active_at DESC LIMIT ?", (limit,)
        )
        return [dict(r) for r in cur.fetchall()]

    def last_session(self) -> Optional[str]:
        cur = self.conn.execute("SELECT id FROM sessions ORDER BY last_active_at DESC LIMIT 1")
        row = cur.fetchone()
        return row["id"] if row else None

    # ---------------- messages ----------------

    def log_message(self, session_id: str, role: str, text: str,
                    story_key: str = "", meta: Optional[Dict[str, Any]] = None) -> None:
        with _LOCK:
            self.conn.execute(
                "INSERT INTO messages(session_id,role,text,story_key,meta,ts) VALUES(?,?,?,?,?,?)",
                (session_id, role, text, story_key, json.dumps(meta or {}), _now()),
            )
            self.conn.execute("UPDATE sessions SET last_active_at=? WHERE id=?", (_now(), session_id))
            self.conn.commit()

    def get_history(self, session_id: str, limit: int = 20) -> List[Dict[str, Any]]:
        cur = self.conn.execute(
            "SELECT role,text,story_key,ts FROM messages WHERE session_id=? ORDER BY id DESC LIMIT ?",
            (session_id, limit),
        )
        return list(reversed([dict(r) for r in cur.fetchall()]))

    def search_messages(self, query: str, limit: int = 15) -> List[Dict[str, Any]]:
        cur = self.conn.execute(
            "SELECT session_id,role,text,story_key,ts FROM messages "
            "WHERE text LIKE ? ORDER BY id DESC LIMIT ?", (f"%{query}%", limit),
        )
        return [dict(r) for r in cur.fetchall()]

    # ---------------- decisions ----------------

    def log_decision(self, session_id: str, story_key: str, generated: int,
                     approved: int, rejected: int, xray_keys: List[str], comment: str = "") -> None:
        with _LOCK:
            self.conn.execute(
                "INSERT INTO decisions(session_id,story_key,generated,approved,rejected,xray_keys,comment,ts) "
                "VALUES(?,?,?,?,?,?,?,?)",
                (session_id, story_key, generated, approved, rejected,
                 json.dumps(xray_keys or []), comment, _now()),
            )
            self.conn.commit()

    def get_decisions(self, story_key: str = "", limit: int = 20) -> List[Dict[str, Any]]:
        if story_key:
            cur = self.conn.execute(
                "SELECT * FROM decisions WHERE story_key=? ORDER BY id DESC LIMIT ?", (story_key, limit))
        else:
            cur = self.conn.execute("SELECT * FROM decisions ORDER BY id DESC LIMIT ?", (limit,))
        out = []
        for r in cur.fetchall():
            d = dict(r)
            d["xray_keys"] = json.loads(d.get("xray_keys") or "[]")
            out.append(d)
        return out

    # ---------------- pending reviews (durable resume) ----------------

    def add_pending(self, thread_id: str, session_id: str, story_key: str) -> None:
        with _LOCK:
            self.conn.execute(
                "INSERT OR REPLACE INTO pending_reviews(thread_id,session_id,story_key,status,created_at) "
                "VALUES(?,?,?,?,?)", (thread_id, session_id, story_key, "pending", _now()))
            self.conn.commit()

    def resolve_pending(self, thread_id: str) -> None:
        with _LOCK:
            self.conn.execute("UPDATE pending_reviews SET status='resolved' WHERE thread_id=?", (thread_id,))
            self.conn.commit()

    def list_pending(self, story_key: str = "") -> List[Dict[str, Any]]:
        if story_key:
            cur = self.conn.execute(
                "SELECT * FROM pending_reviews WHERE status='pending' AND story_key=? ORDER BY created_at DESC",
                (story_key,))
        else:
            cur = self.conn.execute(
                "SELECT * FROM pending_reviews WHERE status='pending' ORDER BY created_at DESC")
        return [dict(r) for r in cur.fetchall()]

    # ---------------- learning examples (approved/rejected case bodies) ----------------

    def log_examples(self, session_id: str, story_key: str,
                     approved: List[Dict[str, Any]], rejected: List[Dict[str, Any]]) -> None:
        """Persist the actual case bodies so future generations can learn from them."""
        rows = ([("approved", c) for c in (approved or [])]
                + [("rejected", c) for c in (rejected or [])])
        with _LOCK:
            for label, case in rows:
                self.conn.execute(
                    "INSERT INTO examples(session_id,story_key,label,title,body,ts) VALUES(?,?,?,?,?,?)",
                    (session_id, story_key, label, (case.get("title") or "")[:250],
                     json.dumps(case, ensure_ascii=False, default=str), _now()),
                )
            self.conn.commit()

    def get_examples(self, label: str = "approved", limit: int = 5,
                     exclude_story: str = "") -> List[Dict[str, Any]]:
        if exclude_story:
            cur = self.conn.execute(
                "SELECT title,body,story_key,ts FROM examples WHERE label=? AND story_key<>? "
                "ORDER BY id DESC LIMIT ?", (label, exclude_story, limit))
        else:
            cur = self.conn.execute(
                "SELECT title,body,story_key,ts FROM examples WHERE label=? ORDER BY id DESC LIMIT ?",
                (label, limit))
        out = []
        for r in cur.fetchall():
            d = dict(r)
            try:
                d["case"] = json.loads(d.pop("body"))
            except Exception:
                d["case"] = {}
            out.append(d)
        return out

    def count_examples(self, label: str = "approved") -> int:
        cur = self.conn.execute("SELECT COUNT(*) AS n FROM examples WHERE label=?", (label,))
        return int(cur.fetchone()["n"])

    # ---------------- recall (structured summary for a story) ----------------

    def recall_story(self, story_key: str) -> str:
        """A short, human-readable memory of prior work on a story."""
        decisions = self.get_decisions(story_key, limit=5)
        if not decisions:
            return ""
        lines = [f"Memory — prior work on {story_key}:"]
        for d in decisions:
            keys = ", ".join(d["xray_keys"]) or "none"
            lines.append(
                f"  • {d['ts'][:19]}: approved {d['approved']}/{d['generated']} "
                f"(rejected {d['rejected']}) → Xray: {keys}"
            )
        return "\n".join(lines)


_STORE: Optional[MemoryStore] = None


def get_store() -> MemoryStore:
    global _STORE
    if _STORE is None:
        _STORE = MemoryStore()
    return _STORE
