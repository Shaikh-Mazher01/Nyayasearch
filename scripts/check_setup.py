"""Checks your .env and every external service with one tiny call each.

    python -m scripts.check_setup

Run this first when something does not work. It tells you WHICH piece is broken."""
import sys

from app.config import get_settings


def step(name: str, fn) -> bool:
    try:
        detail = fn()
        print(f"[ OK ] {name}: {detail}")
        return True
    except Exception as exc:
        print(f"[FAIL] {name}: {type(exc).__name__}: {str(exc)[:160]}")
        return False


def main() -> None:
    s = get_settings()
    results = []

    results.append(step("sections file", lambda: f"{s.sections_path} exists" if s.sections_path.exists()
                        else (_ for _ in ()).throw(FileNotFoundError("run: python -m ingestion.run_ingest --parse-only"))))

    def groq():
        from llm.groq import build_llms
        reply = build_llms(s).fast.invoke("Reply with the single word: ready")
        return f"model {s.groq_model_fast} says '{str(reply.content).strip()[:30]}'"
    results.append(step("Groq", groq))

    def pinecone():
        from pinecone import Pinecone
        pc = Pinecone(api_key=s.pinecone_api_key)
        names = [i["name"] if isinstance(i, dict) else i.name for i in pc.list_indexes()]
        return f"connected, indexes: {names or 'none yet (ingestion will create it)'}"
    if s.vector_backend == "pinecone":
        results.append(step("Pinecone", pinecone))
    else:
        print("[SKIP] Pinecone: VECTOR_BACKEND=local (embeddings are stored in data/cache/embeddings.npz)")

    def langsmith():
        from langsmith import Client
        next(iter(Client().list_projects(limit=1)), None)
        return f"connected, tracing={'ON' if s.langsmith_tracing else 'OFF'}, project={s.langsmith_project}"
    results.append(step("LangSmith", langsmith))

    def embedder():
        from retrieval.embeddings import Embedder
        vec = Embedder(s.embedding_model).embed_query("test")
        return f"{s.embedding_model} -> {len(vec)} dimensions (index expects {s.embedding_dim})"
    results.append(step("Embedding model (first run downloads it)", embedder))

    sys.exit(0 if all(results) else 1)


if __name__ == "__main__":
    main()
