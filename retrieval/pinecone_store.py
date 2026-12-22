"""Dense retrieval: vectors live in Pinecone (serverless index, cosine metric).

Stored per vector:  id = "BNS-318#0",  values = embedding,  metadata = small fields used for filters.
The full text is NOT stored here (see docstore.py).
"""
import logging
import time

from app.config import Settings
from observability.tracing import traced
from retrieval.chunking import split_for_embedding
from retrieval.embeddings import Embedder
from retrieval.filters import SearchFilters
from retrieval.types import Hit

log = logging.getLogger("pinecone")


def _get(obj, name, default=None):
    """Pinecone returns objects in some SDK versions and dicts in others."""
    if isinstance(obj, dict):
        return obj.get(name, default)
    return getattr(obj, name, default)


class PineconeStore:
    def __init__(self, settings: Settings, embedder: Embedder):
        self.settings = settings
        self.embedder = embedder
        self._pc = None
        self._index = None

    # ---- connection -------------------------------------------------------------
    @property
    def pc(self):
        if self._pc is None:
            from pinecone import Pinecone
            self._pc = Pinecone(api_key=self.settings.pinecone_api_key)
        return self._pc

    @property
    def index(self):
        if self._index is None:
            self._index = self.pc.Index(self.settings.pinecone_index)
        return self._index

    def ensure_index(self) -> None:
        """Create the index if it does not exist yet, then wait until it is ready."""
        from pinecone import ServerlessSpec
        name = self.settings.pinecone_index
        if not self.pc.has_index(name):
            log.info("creating Pinecone index %s", name)
            self.pc.create_index(
                name=name, dimension=self.settings.embedding_dim, metric="cosine",
                spec=ServerlessSpec(cloud=self.settings.pinecone_cloud, region=self.settings.pinecone_region),
            )
        for _ in range(60):
            status = _get(self.pc.describe_index(name), "status", {})
            if _get(status, "ready", False):
                break
            time.sleep(2)
        self._index = None   # re-resolve the host now that the index exists

    # ---- writing ----------------------------------------------------------------
    def upsert_sections(self, sections: list, batch_size: int = 100, replace: bool = False) -> int:
        if replace:
            try:
                self.index.delete(delete_all=True, namespace=self.settings.pinecone_namespace)
            except Exception as exc:   # namespace does not exist yet on the very first run
                log.info("nothing to delete: %s", exc)
        rows = []   # (vector_id, text, metadata)
        for s in sections:
            for vid, text in split_for_embedding(s):
                rows.append((vid, text, {
                    "section_id": s.id, "short": s.short, "section_no": s.section_no,
                    "title": s.title[:200], "status": s.status, "year": s.year,
                }))
        for i in range(0, len(rows), batch_size):
            batch = rows[i:i + batch_size]
            vectors = self.embedder.embed_documents([r[1] for r in batch])
            self.index.upsert(
                vectors=[{"id": r[0], "values": v, "metadata": r[2]} for r, v in zip(batch, vectors)],
                namespace=self.settings.pinecone_namespace,
            )
            log.info("upserted %d / %d vectors", min(i + batch_size, len(rows)), len(rows))
        return len(rows)

    def delete_act(self, short: str) -> int:
        """Removes every vector of one Act (ids look like "BNS-318#0"). Used before a replace-ingest, because serverless
        indexes cannot delete by metadata filter."""
        ns, prefix, ids = self.settings.pinecone_namespace, f"{short.upper()}-", []
        for page in self.index.list(prefix=prefix, namespace=ns):
            ids.extend(page)
        for i in range(0, len(ids), 1000):
            self.index.delete(ids=ids[i:i + 1000], namespace=ns)
        return len(ids)

    # ---- reading ----------------------------------------------------------------
    def search(self, text: str, k: int, filters: SearchFilters, is_hypothetical: bool = False) -> list[Hit]:
        vector = self.embedder.embed_query(text, is_hypothetical=is_hypothetical)
        res = self.index.query(
            vector=vector, top_k=min(k * 3, 100),   # extra, because several parts can belong to one section
            filter=filters.to_pinecone(), include_metadata=True,
            namespace=self.settings.pinecone_namespace,
        )
        best: dict[str, float] = {}
        for m in _get(res, "matches", []) or []:
            sid = _get(_get(m, "metadata", {}) or {}, "section_id") or str(_get(m, "id")).split("#")[0]
            best[sid] = max(best.get(sid, 0.0), float(_get(m, "score", 0.0)))
        ranked = sorted(best.items(), key=lambda kv: kv[1], reverse=True)[:k]
        return [Hit(sid, score, "dense") for sid, score in ranked]

    def vector_count(self) -> int:
        stats = self.index.describe_index_stats()
        namespaces = _get(stats, "namespaces", {}) or {}
        ns = namespaces.get(self.settings.pinecone_namespace)
        return int(_get(ns, "vector_count", 0)) if ns else 0


@traced("dense_search", run_type="retriever")
def dense_search(store: PineconeStore, query: str, k: int, filters: SearchFilters,
                 is_hypothetical: bool = False) -> list[Hit]:
    return store.search(query, k, filters, is_hypothetical)
