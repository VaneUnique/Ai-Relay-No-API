"""SQLite persistence for conversations, messages and settings.

Messages are written when a stage starts and updated while it streams, so a
crash can never lose text the user already saw. `reconcile()` marks anything
left mid-flight as interrupted on the next start.
"""

from __future__ import annotations

import json
import sqlite3
import threading
import time
import uuid
from pathlib import Path

DEFAULTS = {
    "mode": "advanced",
    "app_mode": "relay",
    "primary_source": "final_stage",
    "reuse_chat": True,
    "notifications": True,
    "minimize_to_tray": True,
    "launch_at_login": False,
    "background_mode": False,
    "sounds": True,
    "hydrogen_mode": None,
    "neon_mode": None,
    # Chat mode: which models take part, and the explicit discussion limits.
    "chat_participants": ["gemini_hydrogen", "gpt_free", "gemini_neon"],
    "chat_max_rounds": 3,
    "chat_max_seconds": 600,
    "chat_stop_on_consensus": True,
}

SCHEMA = """
CREATE TABLE IF NOT EXISTS conversations (
    id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    mode TEXT NOT NULL,
    created REAL NOT NULL,
    updated REAL NOT NULL,
    final_text TEXT,
    error TEXT
);
CREATE TABLE IF NOT EXISTS messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    conversation_id TEXT NOT NULL,
    sender TEXT NOT NULL,
    stage_id TEXT,
    role TEXT NOT NULL,
    content TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL,
    seconds REAL,
    created REAL NOT NULL,
    round INTEGER,
    chat_status TEXT
);
CREATE INDEX IF NOT EXISTS idx_messages_conv
    ON messages(conversation_id, id);
CREATE TABLE IF NOT EXISTS settings (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS model_modes (
    slot TEXT PRIMARY KEY,
    label TEXT NOT NULL
);
"""


class Storage:
    def __init__(self, path: Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._db = sqlite3.connect(self.path, check_same_thread=False)
        self._db.row_factory = sqlite3.Row
        with self._lock:
            self._db.executescript(SCHEMA)
            self._migrate()
            self._db.commit()
        self.reconcile()

    def _migrate(self) -> None:
        """Add columns that older relay-only databases do not have."""
        columns = {
            row["name"] for row in self._db.execute("PRAGMA table_info(messages)")
        }
        if "round" not in columns:
            self._db.execute("ALTER TABLE messages ADD COLUMN round INTEGER")
        if "chat_status" not in columns:
            self._db.execute("ALTER TABLE messages ADD COLUMN chat_status TEXT")

    # -- conversations ----------------------------------------------------
    def create_conversation(self, title: str, mode: str) -> str:
        conversation_id = uuid.uuid4().hex[:12]
        now = time.time()
        with self._lock:
            self._db.execute(
                "INSERT INTO conversations (id, title, mode, created, updated)"
                " VALUES (?, ?, ?, ?, ?)",
                (conversation_id, title, mode, now, now),
            )
            self._db.commit()
        return conversation_id

    def touch_conversation(self, conversation_id: str) -> None:
        with self._lock:
            self._db.execute(
                "UPDATE conversations SET updated = ? WHERE id = ?",
                (time.time(), conversation_id),
            )
            self._db.commit()

    def finish_conversation(self, conversation_id: str, final_text: str) -> None:
        with self._lock:
            self._db.execute(
                "UPDATE conversations SET final_text = ?, error = NULL, updated = ?"
                " WHERE id = ?",
                (final_text, time.time(), conversation_id),
            )
            self._db.commit()

    def set_conversation_mode(self, conversation_id: str, mode: str) -> None:
        """A follow-up run may use a different pipeline; history must say so."""
        with self._lock:
            self._db.execute(
                "UPDATE conversations SET mode = ?, updated = ? WHERE id = ?",
                (mode, time.time(), conversation_id),
            )
            self._db.commit()

    def set_conversation_error(self, conversation_id: str, error: str) -> None:
        with self._lock:
            self._db.execute(
                "UPDATE conversations SET error = ?, updated = ? WHERE id = ?",
                (error, time.time(), conversation_id),
            )
            self._db.commit()

    def list_conversations(self, limit: int = 100) -> list[dict]:
        with self._lock:
            rows = self._db.execute(
                "SELECT id, title, mode, created, updated, error,"
                " substr(coalesce(final_text, ''), 1, 200) AS preview"
                " FROM conversations ORDER BY updated DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return [dict(row) for row in rows]

    def get_conversation(self, conversation_id: str) -> dict | None:
        with self._lock:
            row = self._db.execute(
                "SELECT * FROM conversations WHERE id = ?", (conversation_id,)
            ).fetchone()
            if row is None:
                return None
            messages = self._db.execute(
                "SELECT * FROM messages WHERE conversation_id = ?"
                " ORDER BY id ASC",
                (conversation_id,),
            ).fetchall()
        data = dict(row)
        data["messages"] = [dict(m) for m in messages]
        return data

    def delete_conversation(self, conversation_id: str) -> bool:
        with self._lock:
            cur = self._db.execute(
                "DELETE FROM conversations WHERE id = ?", (conversation_id,)
            )
            self._db.execute(
                "DELETE FROM messages WHERE conversation_id = ?", (conversation_id,)
            )
            self._db.commit()
        return cur.rowcount > 0

    # -- messages ---------------------------------------------------------
    def add_message(
        self,
        conversation_id: str,
        sender: str,
        stage_id: str | None,
        role: str,
        content: str,
        status: str,
        round_no: int | None = None,
        chat_status: str | None = None,
    ) -> int:
        now = time.time()
        with self._lock:
            cur = self._db.execute(
                "INSERT INTO messages"
                " (conversation_id, sender, stage_id, role, content, status,"
                " created, round, chat_status)"
                " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    conversation_id,
                    sender,
                    stage_id,
                    role,
                    content,
                    status,
                    now,
                    round_no,
                    chat_status,
                ),
            )
            self._db.execute(
                "UPDATE conversations SET updated = ? WHERE id = ?",
                (now, conversation_id),
            )
            self._db.commit()
            return int(cur.lastrowid)

    def update_message(
        self,
        message_id: int,
        content: str | None = None,
        status: str | None = None,
        seconds: float | None = None,
        chat_status: str | None = None,
    ) -> None:
        sets: list[str] = []
        values: list[object] = []
        if content is not None:
            sets.append("content = ?")
            values.append(content)
        if status is not None:
            sets.append("status = ?")
            values.append(status)
        if seconds is not None:
            sets.append("seconds = ?")
            values.append(round(seconds, 1))
        if chat_status is not None:
            sets.append("chat_status = ?")
            values.append(chat_status)
        if not sets:
            return
        values.append(message_id)
        with self._lock:
            self._db.execute(
                f"UPDATE messages SET {', '.join(sets)} WHERE id = ?", values
            )
            self._db.commit()

    # -- settings ---------------------------------------------------------
    def settings(self) -> dict:
        with self._lock:
            rows = self._db.execute("SELECT key, value FROM settings").fetchall()
        data = dict(DEFAULTS)
        for row in rows:
            try:
                data[row["key"]] = json.loads(row["value"])
            except json.JSONDecodeError:
                data[row["key"]] = row["value"]
        return data

    def update_settings(self, patch: dict) -> dict:
        with self._lock:
            for key, value in patch.items():
                if key not in DEFAULTS:
                    continue
                self._db.execute(
                    "INSERT INTO settings (key, value) VALUES (?, ?)"
                    " ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                    (key, json.dumps(value)),
                )
            self._db.commit()
        return self.settings()

    def mode_mapping(self) -> dict:
        with self._lock:
            rows = self._db.execute("SELECT slot, label FROM model_modes").fetchall()
        return {row["slot"]: row["label"] for row in rows}

    def set_mode_mapping(self, slot: str, label: str | None) -> dict:
        with self._lock:
            if label:
                self._db.execute(
                    "INSERT INTO model_modes (slot, label) VALUES (?, ?)"
                    " ON CONFLICT(slot) DO UPDATE SET label = excluded.label",
                    (slot, label),
                )
            else:
                self._db.execute("DELETE FROM model_modes WHERE slot = ?", (slot,))
            self._db.commit()
        return self.mode_mapping()

    # -- crash recovery ---------------------------------------------------
    def reconcile(self) -> int:
        """Anything still 'running' belongs to a process that died."""
        with self._lock:
            rows = self._db.execute(
                "SELECT DISTINCT conversation_id FROM messages WHERE status = 'running'"
            ).fetchall()
            now = time.time()
            for row in rows:
                self._db.execute(
                    "UPDATE messages SET status = 'error'"
                    " WHERE conversation_id = ? AND status = 'running'",
                    (row["conversation_id"],),
                )
                self._db.execute(
                    "UPDATE messages SET chat_status = 'failed'"
                    " WHERE conversation_id = ? AND role = 'chat'"
                    " AND status = 'error' AND chat_status IS NULL",
                    (row["conversation_id"],),
                )
                self._db.execute(
                    "UPDATE conversations SET error = ?, updated = ? WHERE id = ?",
                    (
                        "interrupted: the app stopped while this run was in progress",
                        now,
                        row["conversation_id"],
                    ),
                )
            self._db.commit()
        return len(rows)

    def close(self) -> None:
        with self._lock:
            self._db.close()
