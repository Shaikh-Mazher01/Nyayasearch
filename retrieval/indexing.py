"""Build the search indexes from parsed sections.
BM25 is rebuilt in memory when the API starts, so the only thing to build here is Pinecone."""
import logging

from app.config import Settings
from retrieval.embeddings import Embedder
from retrieval.pinecone_store import PineconeStore

log = logging.getLogger("indexing")


def build_indexes(settings: Settings, sections: list) -> None:
    if settings.vector_backend == "local":
        from retrieval.docstore import DocStore
        from retrieval.local_store import LocalVectorStore
        store = LocalVectorStore(Embedder(settings.embedding_model), DocStore(sections),
                                 settings.cache_dir / "embeddings.npz")
        print(f"Local index: {store.build()} vectors for {len(sections)} sections -> {store.path}")
        return
    if not settings.pinecone_api_key:
        raise SystemExit("PINECONE_API_KEY is empty - set it in .env (or run with --parse-only).")
    store = PineconeStore(settings, Embedder(settings.embedding_model))
    store.ensure_index()
    n = store.upsert_sections(sections, replace=True)
    print(f"Pinecone: upserted {n} vectors for {len(sections)} sections into '{settings.pinecone_index}'")
