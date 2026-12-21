"""Builds the local vector index (data/cache/embeddings.npz) from data/processed/sections.jsonl.

    python -m scripts.build_local_index

Needs the embedding model (downloaded on first use) but NO Pinecone account. It is also built automatically the first
time VECTOR_BACKEND=local is used, and rebuilt whenever the sections or the embedding model change.
"""
import time

from app.config import get_settings
from retrieval.docstore import DocStore
from retrieval.embeddings import Embedder
from retrieval.local_store import LocalVectorStore


def main() -> None:
    s = get_settings()
    store = LocalVectorStore(Embedder(s.embedding_model), DocStore.load(s.sections_path), s.cache_dir / "embeddings.npz")
    start = time.perf_counter()
    count = store.build()
    print(f"{count} vectors -> {store.path} ({time.perf_counter() - start:.1f}s)")


if __name__ == "__main__":
    main()
