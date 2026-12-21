"""Semantic cache: answer a paraphrase of an earlier question from the stored answer.

Two backends:
  * embedding - cosine similarity of question embeddings (needs the local embedding model)
  * lexical   - Jaccard similarity of word sets (no vectors at all)

Legal answers are risky to reuse, so this cache is deliberately strict (see CacheManager for the gates):
high threshold, same scope (config + models + corpus version + language), and never for questions that name a section.
"""
import json
import re
import sqlite3
import threading
import time
from pathlib import Path

import numpy as np

_WORD = re.compile(r"\w+")
_STOP = {"the", "a", "an", "is", "are", "to", "of", "in", "on", "and", "or", "my", "me", "i", "it", "for", "was", "be"}


def _tokens(text: str) -> frozenset:
    return frozenset(w for w in _WORD.findall(text.lower()) if w not in _STOP)


class SemanticCache:
    def __init__(self, path: str | Path = ":memory:", threshold: float = 0.94, embedder=None, max_items: int = 5000):
        self.embedder, self.threshold, self.max_items = embedder, threshold, max_items
        if str(path) != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self._db = sqlite3.connect(str(path), check_same_thread=False)
        self._db.execute("CREATE TABLE IF NOT EXISTS sem (id INTEGER PRIMARY KEY AUTOINCREMENT, scope TEXT, "
                         "question TEXT, vec BLOB, result TEXT, t REAL)")
        self._db.commit()
        self._lock = threading.Lock()
        self._rows: list[dict] = []
        self._matrix = None
        self.hits = 0
        self.misses = 0
        self._load()

    @property
    def backend(self) -> str:
        return "embedding" if self.embedder is not None else "lexical"

    # ---- storage ---------------------------------------------------------------
    def _load(self) -> None:
        for scope, question, vec, result in self._db.execute(
                "SELECT scope, question, vec, result FROM sem ORDER BY id DESC LIMIT ?", (self.max_items,)):
            if self.embedder is not None and vec is None:
                continue                                           # stored by the lexical backend
            self._rows.append({"scope": scope, "question": question, "tokens": _tokens(question),
                               "vec": np.frombuffer(vec, dtype=np.float32) if vec is not None else None,
                               "result": json.loads(result)})
        self._rebuild_matrix()

    def _rebuild_matrix(self) -> None:
        if self.embedder is not None and self._rows:
            self._matrix = np.vstack([r["vec"] for r in self._rows])
        else:
            self._matrix = None

    def _embed(self, text: str) -> np.ndarray:
        return np.asarray(self.embedder.embed_query(text), dtype=np.float32)

    # ---- public ----------------------------------------------------------------
    def lookup(self, question: str, scope: str):
        """Returns (result, similarity) or None."""
        with self._lock:
            rows, matrix = list(self._rows), self._matrix
        if not rows:
            self.misses += 1
            return None
        if self.embedder is not None:
            sims = matrix @ self._embed(question)                   # embeddings are normalised: dot = cosine
        else:
            q = _tokens(question)
            sims = np.array([len(q & r["tokens"]) / len(q | r["tokens"]) if (q | r["tokens"]) else 0.0 for r in rows])
        for i in np.argsort(-sims)[:5]:
            if sims[i] < self.threshold:
                break
            if rows[i]["scope"] == scope:
                self.hits += 1
                return rows[i]["result"], float(sims[i])
        self.misses += 1
        return None

    def add(self, question: str, scope: str, result: dict) -> None:
        vec = self._embed(question) if self.embedder is not None else None
        with self._lock:
            self._rows.insert(0, {"scope": scope, "question": question, "tokens": _tokens(question),
                                  "vec": vec, "result": result})
            del self._rows[self.max_items:]
            self._rebuild_matrix()
            with self._db:
                self._db.execute("INSERT INTO sem (scope, question, vec, result, t) VALUES (?, ?, ?, ?, ?)",
                                 (scope, question, vec.tobytes() if vec is not None else None,
                                  json.dumps(result, ensure_ascii=False), time.time()))

    def clear(self) -> None:
        with self._lock, self._db:
            self._rows, self._matrix = [], None
            self._db.execute("DELETE FROM sem")

    def __len__(self) -> int:
        return len(self._rows)
