"""Persistent key-value cache on SQLite (one file, no server, safe to share between runs).

Keys are SHA-256 hashes of everything that can change the value (model, prompt, config, corpus version ...),
so a changed prompt or config can never return a stale value. Errors are never stored.
"""
import hashlib
import json
import sqlite3
import threading
import time
from pathlib import Path


class KVCache:
    def __init__(self, path: str | Path = ":memory:", ttl_s: float | None = None):
        if str(path) != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self._db = sqlite3.connect(str(path), check_same_thread=False)
        self._db.execute("CREATE TABLE IF NOT EXISTS kv (k TEXT PRIMARY KEY, v TEXT NOT NULL, t REAL NOT NULL)")
        self._db.commit()
        self._lock = threading.Lock()
        self.ttl_s = ttl_s or None
        self.enabled = True
        self.hits = 0
        self.misses = 0

    @staticmethod
    def key(*parts) -> str:
        """Stable hash of any JSON-able parts."""
        raw = json.dumps(parts, sort_keys=True, ensure_ascii=False, default=str)
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()

    def get(self, key: str):
        if not self.enabled:
            return None
        with self._lock:
            row = self._db.execute("SELECT v, t FROM kv WHERE k = ?", (key,)).fetchone()
        if row and (self.ttl_s is None or time.time() - row[1] < self.ttl_s):
            self.hits += 1
            return json.loads(row[0])
        self.misses += 1
        return None

    def set(self, key: str, value) -> None:
        if not self.enabled:
            return
        with self._lock, self._db:
            self._db.execute("INSERT OR REPLACE INTO kv (k, v, t) VALUES (?, ?, ?)",
                             (key, json.dumps(value, ensure_ascii=False), time.time()))

    def clear(self) -> None:
        with self._lock, self._db:
            self._db.execute("DELETE FROM kv")

    def __len__(self) -> int:
        with self._lock:
            return self._db.execute("SELECT COUNT(*) FROM kv").fetchone()[0]

    def stats(self) -> dict:
        total = self.hits + self.misses
        return {"entries": len(self), "hits": self.hits, "misses": self.misses,
                "hit_rate": round(self.hits / total, 3) if total else 0.0}
