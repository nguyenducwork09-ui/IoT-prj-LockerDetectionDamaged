"""Đệm telemetry/sự kiện vào SQLite khi mất Internet và gửi bù khi kết nối lại CoreIOT (TV2)."""

from __future__ import annotations

import sqlite3
import threading
import time
from pathlib import Path


class OfflineBuffer:
    def __init__(self, db_path: str = "gateway/offline_buffer.db") -> None:
        self._db_path = Path(db_path)
        self._db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._conn = sqlite3.connect(str(self._db_path), check_same_thread=False)
        self._conn.execute(
            """
            CREATE TABLE IF NOT EXISTS buffered_messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                topic TEXT NOT NULL,
                payload TEXT NOT NULL,
                created_at REAL NOT NULL
            )
            """
        )
        self._conn.commit()

    def enqueue(self, topic: str, payload: str) -> int:
        with self._lock:
            cur = self._conn.execute(
                "INSERT INTO buffered_messages (topic, payload, created_at) VALUES (?, ?, ?)",
                (topic, payload, time.time()),
            )
            self._conn.commit()
            return int(cur.lastrowid)

    def peek_batch(self, limit: int = 50) -> list[tuple[int, str, str]]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT id, topic, payload FROM buffered_messages ORDER BY id ASC LIMIT ?",
                (limit,),
            ).fetchall()
            return [(int(r[0]), str(r[1]), str(r[2])) for r in rows]

    def delete_ids(self, ids: list[int]) -> None:
        if not ids:
            return
        placeholders = ",".join("?" for _ in ids)
        with self._lock:
            self._conn.execute(
                f"DELETE FROM buffered_messages WHERE id IN ({placeholders})",
                ids,
            )
            self._conn.commit()

    def count(self) -> int:
        with self._lock:
            row = self._conn.execute("SELECT COUNT(*) FROM buffered_messages").fetchone()
            return int(row[0]) if row else 0

    def close(self) -> None:
        with self._lock:
            self._conn.close()
