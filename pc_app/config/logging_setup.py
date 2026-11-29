"""Structured rotating logging with live ring-buffer access for the dashboard."""

from __future__ import annotations

import logging
from collections import deque
from datetime import datetime, timezone
from logging.handlers import RotatingFileHandler
from typing import Callable

from pc_app.config.settings import LOGS_DIR


class MemoryRingHandler(logging.Handler):
    """Keeps the most recent log records in memory for live dashboard streaming."""

    def __init__(self, maxlen: int = 300) -> None:
        super().__init__()
        self.records: deque[dict[str, str]] = deque(maxlen=maxlen)
        self._listeners: list[Callable[[dict[str, str]], None]] = []

    def add_listener(self, cb: Callable[[dict[str, str]], None]) -> None:
        self._listeners.append(cb)

    def emit(self, record: logging.LogRecord) -> None:
        entry = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": self.format(record),
        }
        self.records.append(entry)
        for cb in list(self._listeners):
            try:
                cb(entry)
            except Exception:
                pass


_RING_HANDLER: MemoryRingHandler | None = None


def setup_logging(level: int = logging.INFO) -> MemoryRingHandler:
    """Configure console, rotating file, and in-memory ring logging."""
    global _RING_HANDLER
    if _RING_HANDLER is not None:
        return _RING_HANDLER

    LOGS_DIR.mkdir(parents=True, exist_ok=True)
    fmt = logging.Formatter("%(asctime)s [%(levelname)s] %(name)s: %(message)s")

    root = logging.getLogger("c3bot")
    root.setLevel(level)
    root.handlers.clear()

    console = logging.StreamHandler()
    console.setFormatter(fmt)
    root.addHandler(console)

    file_handler = RotatingFileHandler(
        LOGS_DIR / "c3bot.log",
        maxBytes=2 * 1024 * 1024,
        backupCount=3,
        encoding="utf-8",
    )
    file_handler.setFormatter(fmt)
    root.addHandler(file_handler)

    ring = MemoryRingHandler(maxlen=300)
    ring.setFormatter(logging.Formatter("%(message)s"))
    root.addHandler(ring)

    _RING_HANDLER = ring
    return ring


def get_recent_logs(limit: int = 100) -> list[dict[str, str]]:
    if _RING_HANDLER is None:
        return []
    items = list(_RING_HANDLER.records)
    return items[-limit:]
