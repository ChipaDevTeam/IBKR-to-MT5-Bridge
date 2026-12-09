"""Idempotency store: remembers the response for every order id so retries are safe."""

from __future__ import annotations

import json
import sqlite3
import threading
from typing import Any


class IdempotencyStore:
    """SQLite-backed ``id -> response`` map. Use ``":memory:"`` for a non-persistent store."""

    def __init__(self, path: str = ":memory:") -> None:
        self._lock = threading.Lock()
        self._db = sqlite3.connect(path, check_same_thread=False)
        self._db.execute(
            "CREATE TABLE IF NOT EXISTS orders ("
            "id TEXT PRIMARY KEY, response TEXT NOT NULL, "
            "created REAL NOT NULL DEFAULT (strftime('%s','now')))"
        )
        self._db.commit()

    def get(self, msg_id: str) -> dict[str, Any] | None:
        with self._lock:
            row = self._db.execute("SELECT response FROM orders WHERE id = ?", (msg_id,)).fetchone()
        return json.loads(row[0]) if row else None

    def put(self, msg_id: str, response: dict[str, Any]) -> None:
        with self._lock:
            self._db.execute(
                "INSERT OR REPLACE INTO orders (id, response) VALUES (?, ?)",
                (msg_id, json.dumps(response, default=str)),
            )
            self._db.commit()

    def count(self) -> int:
        with self._lock:
            return int(self._db.execute("SELECT COUNT(*) FROM orders").fetchone()[0])

    def prune(self, keep_last: int = 100_000) -> None:
        with self._lock:
            self._db.execute(
                "DELETE FROM orders WHERE rowid NOT IN "
                "(SELECT rowid FROM orders ORDER BY rowid DESC LIMIT ?)",
                (keep_last,),
            )
            self._db.commit()

    def close(self) -> None:
        with self._lock:
            self._db.close()
