"""Local dense retrieval: the same job as PineconeStore, with no network and no cloud account.

All vectors live in one numpy matrix saved to data/cache/embeddings.npz. For this corpus (~1.4k sections, a few
thousand vector parts) a brute-force dot product takes well under a millisecond, so a managed vector database
adds latency without adding anything. Set VECTOR_BACKEND=local to use it.
The file is rebuilt automatically when the sections or the embedding model change (fingerprint check).
"""
import hashlib
import logging
from pathlib import Path

import numpy as np

from retrieval.chunking import split_for_embedding
from retrieval.filters import SearchFilters
from retrieval.types import Hit

log = logging.getLogger("local_store")


class LocalVectorStore:
    def __init__(self, embedder, docstore, path: Path):
        self.embedder, self.docstore, self.path = embedder, docstore, Path(path)
        self._ids: list[str] | None = None        # one entry per vector part: "BNS-318#0"
        self._matrix: np.ndarray | None = None

    # ---- building ---------------------------------------------------------------
    def _parts(self) -> list[tuple[str, str]]:
        return [part for s in self.docstore.all() for part in split_for_embedding(s)]

    def _fingerprint(self, parts) -> str:
        h = hashlib.sha256(getattr(self.embedder, "model_name", "").encode())
        for vid, text in parts:
            h.update(vid.encode())
            h.update(hashlib.sha1(text.encode("utf-8")).digest())
        return h.hexdigest()

    def build(self) -> int:
        parts = self._parts()
        log.info("embedding %d parts locally", len(parts))
        matrix = np.asarray(self.embedder.embed_documents([t for _, t in parts]), dtype=np.float32) if parts \
            else np.zeros((0, 1), dtype=np.float32)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        np.savez_compressed(self.path, matrix=matrix, ids=np.array([v for v, _ in parts]),
                            fingerprint=np.array(self._fingerprint(parts)))
        self._ids, self._matrix = [v for v, _ in parts], matrix
        return len(parts)

    def _ensure(self) -> None:
        if self._matrix is not None:
            return
        parts = self._parts()
        if self.path.exists():
            data = np.load(self.path, allow_pickle=False)
            if str(data["fingerprint"]) == self._fingerprint(parts):
                self._ids, self._matrix = [str(x) for x in data["ids"]], data["matrix"]
                return
            log.info("sections or embedding model changed: rebuilding %s", self.path)
        self.build()

    # ---- same interface as PineconeStore ----------------------------------------
    def ensure_index(self) -> None:
        pass

    def upsert_sections(self, sections: list, batch_size: int = 100, replace: bool = False) -> int:
        self._matrix = None                         # the docstore already holds the new sections: rebuild lazily
        self._ensure()
        return sum(len(split_for_embedding(s)) for s in sections)

    def delete_act(self, short: str) -> int:
        self._matrix = None                         # nothing stored remotely: the next search rebuilds from the docstore
        return 0

    def vector_count(self) -> int:
        self._ensure()
        return len(self._ids or [])

    def search(self, text: str, k: int, filters: SearchFilters, is_hypothetical: bool = False) -> list[Hit]:
        self._ensure()
        if not self._ids:
            return []
        query = np.asarray(self.embedder.embed_query(text, is_hypothetical=is_hypothetical), dtype=np.float32)
        sims = self._matrix @ query
        best: dict[str, float] = {}
        for i in np.argsort(-sims)[: min(len(sims), k * 6)]:       # extra, because several parts can belong to one section
            sid = self._ids[i].split("#")[0]
            section = self.docstore.get(sid)
            if section is None or not filters.allows(section.short, section.status):
                continue
            best.setdefault(sid, float(sims[i]))                    # sorted by similarity: first hit per section is its best
        return [Hit(sid, score, "dense") for sid, score in list(best.items())[:k]]
