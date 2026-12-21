# simple_rag1.py  - smallest useful RAG + batch timing runner 
import json
import os
import time
from dotenv import load_dotenv
from sentence_transformers import SentenceTransformer
from pinecone import Pinecone
from langchain_groq import ChatGroq
from langsmith import traceable

load_dotenv()
emb = SentenceTransformer("BAAI/bge-small-en-v1.5")
index = Pinecone(api_key=os.environ["PINECONE_API_KEY"]).Index(
    os.environ.get("PINECONE_INDEX", "nyayasearch")
)
llm = ChatGroq(
    model=os.environ.get("GROQ_MODEL_ANSWER", "qwen/qwen3.8-27b"),
    temperature=0,
)
sections = {
    s["id"]: s
    for s in map(json.loads, open("data/processed/sections.jsonl", encoding="utf-8"))
}
PREFIX = "Represent this sentence for searching relevant passages: "

QUESTIONS = [
    "my landlord is not returning my security deposit",
    "What is Section 318 of BNS?",
    "personation computer resource",
    "What is the BNS equivalent of IPC 420?",
    "What is the punishment under Section 999 of BNS?",
]


@traceable(name="dense_search", run_type="retriever", tags=["stage:1"])
def dense_search(question: str, k: int = 5) -> list[str]:
    vec = emb.encode(PREFIX + question, normalize_embeddings=True).tolist()
    res = index.query(
        vector=vec,
        top_k=k * 3,
        include_metadata=True,
        namespace=os.environ.get("PINECONE_NAMESPACE", "acts"),
    )
    ids = [m["metadata"]["section_id"] for m in res["matches"]]
    return list(dict.fromkeys(ids))[:k]


@traceable(name="simple_RAG", tags=["stage:1"])
def ask(question: str) -> tuple[list[str], str]:
    ids = dense_search(question)
    context = "\n\n".join(f"[{i}] {sections[i]['text'][:1500]}" for i in ids if i in sections)
    prompt = (
        "Answer ONLY from CONTEXT. After every claim cite the id in brackets, e.g. [BNS-318]. "
        "If CONTEXT does not answer, say you could not find it.\n\n"
        f"CONTEXT:\n{context}\n\nQUESTION: {question}"
    )
    return ids, llm.invoke(prompt).content


if __name__ == "__main__":
    for idx, q in enumerate(QUESTIONS, start=1):
        t0 = time.perf_counter()
        ids, answer = ask(q)
        elapsed_ms = (time.perf_counter() - t0) * 1000
        print(f"\n--- Q{idx}: {q} ---")
        print(f"Total time: {elapsed_ms:.1f} ms | Top IDs: {ids}")
        print(answer)