"""SQLite persistence layer for history, schedules, and smart-home state."""

from __future__ import annotations

import json
import sqlite3
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from pc_app.config.settings import DATA_DIR


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class Database:
    """Thread-safe SQLite store with simple helper methods."""

    def __init__(self, db_path: Path | None = None) -> None:
        self.db_path = db_path or (DATA_DIR / "c3bot.db")
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._init_schema()

    def _init_schema(self) -> None:
        with self._lock:
            cur = self._conn.cursor()
            cur.executescript(
                """
                CREATE TABLE IF NOT EXISTS conversations (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    role TEXT NOT NULL,
                    content TEXT NOT NULL,
                    intent TEXT DEFAULT '',
                    source_type TEXT DEFAULT 'ai',
                    sources_json TEXT DEFAULT '[]',
                    expression TEXT DEFAULT 'idle',
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS command_history (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    transcript TEXT NOT NULL,
                    intent TEXT NOT NULL,
                    module TEXT NOT NULL,
                    reply TEXT NOT NULL,
                    source TEXT DEFAULT 'voice',
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS timers (
                    id TEXT PRIMARY KEY,
                    label TEXT NOT NULL,
                    duration_sec INTEGER NOT NULL,
                    remaining_sec INTEGER NOT NULL,
                    status TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS alarms (
                    id TEXT PRIMARY KEY,
                    label TEXT NOT NULL,
                    time_hhmm TEXT NOT NULL,
                    repeat_days_json TEXT NOT NULL,
                    enabled INTEGER NOT NULL DEFAULT 1,
                    snooze_minutes INTEGER NOT NULL DEFAULT 5,
                    snoozed_until TEXT DEFAULT '',
                    last_triggered_date TEXT DEFAULT '',
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS reminders (
                    id TEXT PRIMARY KEY,
                    text TEXT NOT NULL,
                    remind_at TEXT NOT NULL,
                    completed INTEGER NOT NULL DEFAULT 0,
                    announced INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS relay_states (
                    channel INTEGER PRIMARY KEY,
                    name TEXT NOT NULL,
                    gpio INTEGER NOT NULL,
                    is_on INTEGER NOT NULL DEFAULT 0,
                    updated_at TEXT NOT NULL
                );
                """
            )
            self._conn.commit()
            self._seed_default_relays()

    def _seed_default_relays(self) -> None:
        defaults = [
            (1, "room_light", 5),
            (2, "desk_lamp", 4),
            (3, "strip_light", 14),
            (4, "aux_appliance", 12),
        ]
        now = utc_now_iso()
        for ch, name, gpio in defaults:
            self._conn.execute(
                """
                INSERT OR IGNORE INTO relay_states (channel, name, gpio, is_on, updated_at)
                VALUES (?, ?, ?, 0, ?)
                """,
                (ch, name, gpio, now),
            )
        self._conn.commit()

    def execute(self, sql: str, params: tuple[Any, ...] = ()) -> int:
        with self._lock:
            cur = self._conn.execute(sql, params)
            self._conn.commit()
            return cur.lastrowid

    def fetch_all(self, sql: str, params: tuple[Any, ...] = ()) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute(sql, params).fetchall()
            return [dict(r) for r in rows]

    def fetch_one(self, sql: str, params: tuple[Any, ...] = ()) -> dict[str, Any] | None:
        with self._lock:
            row = self._conn.execute(sql, params).fetchone()
            return dict(row) if row else None

    def add_conversation(
        self,
        role: str,
        content: str,
        intent: str = "",
        source_type: str = "ai",
        sources: list[dict[str, str]] | None = None,
        expression: str = "idle",
    ) -> int:
        return self.execute(
            """
            INSERT INTO conversations (role, content, intent, source_type, sources_json, expression, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (role, content, intent, source_type, json.dumps(sources or []), expression, utc_now_iso()),
        )

    def get_conversations(self, limit: int = 50) -> list[dict[str, Any]]:
        rows = self.fetch_all(
            "SELECT * FROM conversations ORDER BY id DESC LIMIT ?",
            (limit,),
        )
        rows.reverse()
        for r in rows:
            try:
                r["sources"] = json.loads(r.pop("sources_json", "[]"))
            except Exception:
                r["sources"] = []
        return rows

    def clear_conversations(self) -> None:
        self.execute("DELETE FROM conversations")

    def add_command_history(
        self, transcript: str, intent: str, module: str, reply: str, source: str = "voice"
    ) -> int:
        return self.execute(
            """
            INSERT INTO command_history (transcript, intent, module, reply, source, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (transcript, intent, module, reply, source, utc_now_iso()),
        )

    def get_command_history(self, limit: int = 50) -> list[dict[str, Any]]:
        return self.fetch_all(
            "SELECT * FROM command_history ORDER BY id DESC LIMIT ?",
            (limit,),
        )

    def close(self) -> None:
        with self._lock:
            self._conn.close()
