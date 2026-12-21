import re
import time
from rank_bm25 import BM25Okapi
from langsmith import traceable
from simple_rag1 import dense_search, sections, llm

tok = lambda t: re.findall(r"\w+", t.lower())
ids_all = list(sections)
bm25 = BM25Okapi(
    [
        tok(f"{s['short']} section {s['section_no']} {s['title']} {s['text']}")
        for s in sections.values()
    ]
)

QUESTIONS = [
    "my landlord is not returning my security deposit",
    "What is Section 318 of BNS?",
    "personation computer resource",
    "What is the BNS equivalent of IPC 420?",
    "What is the punishment under Section 999 of BNS?",
]


@traceable(name="bm25_search", run_type="retriever", tags=["stage:2"])
def bm25_search(q: str, k: int = 20) -> list[str]:
    scores = bm25.get_scores(tok(q))
    top = sorted(range(len(scores)), key=lambda i: scores[i], reverse=True)[:k]
    return [ids_all[i] for i in top if scores[i] > 0]


@traceable(name="rrf", tags=["stage:2"])
def rrf(lists: list[list[str]], k: int = 60) -> list[str]:
    score = {}
    for ids in lists:
        for rank, sid in enumerate(ids, start=1):
            score[sid] = score.get(sid, 0.0) + 1.0 / (k + rank)
    return sorted(score, key=score.get, reverse=True)


@traceable(name="hybrid_search", run_type="retriever", tags=["stage:2"])
def hybrid(q: str, k: int = 5) -> list[str]:
    bm_ids = bm25_search(q, 20)
    de_ids = dense_search(q, 20)
    print(f"  BM25 top 5 : {bm_ids[:5]}")
    print(f"  Dense top 5: {de_ids[:5]}")
    return rrf([bm_ids, de_ids])[:k]


@traceable(name="hybrid_search", tags=["stage:2"])
def ask(question: str) -> tuple[list[str], str]:
    ids = hybrid(question, k=5)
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
        print(f"\n=== Q{idx}: {q} ===")
        print(f"Total time: {elapsed_ms:.1f} ms | Fused top 5: {ids}")
        print(answer)