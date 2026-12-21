import time
from sentence_transformers import CrossEncoder
from langsmith import traceable
from simple_rag1 import llm, sections
from rag2 import hybrid

ce = CrossEncoder("cross-encoder/ms-marco-MiniLM-L-6-v2")

QUESTIONS = [
    "my landlord is not returning my security deposit",
    "What is Section 318 of BNS?",
    "personation computer resource",
    "What is the BNS equivalent of IPC 420?",
    "What is the punishment under Section 999 of BNS?",
]


@traceable(name="rerank", tags=["stage:3"])
def rerank(question: str, ids: list[str], top: int = 6) -> list[str]:
    pairs = [
        (question, f"{sections[i]['act_name']} Section {sections[i]['section_no']} {sections[i]['title']}. {sections[i]['text'][:1800]}")
        for i in ids
        if i in sections
    ]
    scores = ce.predict(pairs)
    valid_ids = [i for i in ids if i in sections]
    order = sorted(zip(valid_ids, scores), key=lambda x: x[1], reverse=True)
    print("  Rerank scores:", [(sid, round(float(sc), 3)) for sid, sc in order[:top]])
    return [sid for sid, _ in order[:top]]


@traceable(name="rerank", tags=["stage:3"])
def ask(question: str) -> tuple[list[str], str]:
    candidates = hybrid(question, k=20)
    top_ids = rerank(question, candidates, top=6)
    context = "\n\n".join(f"[{i}] {sections[i]['text'][:1500]}" for i in top_ids if i in sections)
    prompt = (
        "Answer ONLY from CONTEXT. After every claim cite the id in brackets, e.g. [BNS-318]. "
        "If CONTEXT does not answer, say you could not find it.\n\n"
        f"CONTEXT:\n{context}\n\nQUESTION: {question}"
    )
    return top_ids, llm.invoke(prompt).content


if __name__ == "__main__":
    for idx, q in enumerate(QUESTIONS, start=1):
        t0 = time.perf_counter()
        top_ids, answer = ask(q)
        elapsed_ms = (time.perf_counter() - t0) * 1000
        print(f"\n=== Q{idx}: {q} ===")
        print(f"Total time: {elapsed_ms:.1f} ms | Top 6 after rerank: {top_ids}")
        print(answer)