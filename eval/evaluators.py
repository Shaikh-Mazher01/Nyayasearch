"""Custom evaluators. Each one is a small pure function over plain dicts (easy to test), plus a thin
wrapper with the (run, example) signature that LangSmith experiments expect.

`outputs`   = what the pipeline returned:  answer, citation_ids, context_ids, route, flags
`reference` = the golden row:              gold_ids, type
"""
import re

from eval.metrics import hit_rate_at_k, mrr
from guardrails.output_guard import DISCLAIMER


def citation_accuracy(outputs: dict) -> float:
    """Handbook metric: every section cited in the answer must be in the retrieved context.
    An answer with NO citation fails (except a deliberate refusal)."""
    cited = set(re.findall(r"\[([A-Z]+-\d{1,3}[A-Z]{0,2})\]", outputs.get("answer", "")))
    if outputs.get("route") == "refused":
        return 1.0
    if not cited:
        return 0.0
    return len(cited & set(outputs.get("context_ids", []))) / len(cited)


def has_disclaimer(outputs: dict) -> float:
    answer = outputs.get("answer", "")
    return 1.0 if any(d in answer for d in DISCLAIMER.values()) else 0.0


def zero_citation(outputs: dict) -> float:
    """1.0 = the answer has no valid citation (hallucination risk). Lower is better."""
    return 1.0 if outputs.get("route") != "refused" and not outputs.get("citation_ids") else 0.0


def retrieval_hit(outputs: dict, reference: dict, k: int = 5) -> float:
    return hit_rate_at_k(outputs.get("context_ids", []), reference.get("gold_ids", []), k)


def reciprocal_rank(outputs: dict, reference: dict) -> float:
    return mrr(outputs.get("context_ids", []), reference.get("gold_ids", []))


def cites_gold_section(outputs: dict, reference: dict) -> float:
    """Did the final answer cite a correct section?"""
    return 1.0 if set(outputs.get("citation_ids", [])) & set(reference.get("gold_ids", [])) else 0.0


# ---- LangSmith wrappers: evaluator(run, example) -> {"key", "score"} ---------------------------
def _wrap(key, fn, needs_reference=False):
    def evaluator(run, example):
        outputs = run.outputs or {}
        score = fn(outputs, example.outputs or {}) if needs_reference else fn(outputs)
        return {"key": key, "score": score}
    evaluator.__name__ = key
    return evaluator


LANGSMITH_EVALUATORS = [
    _wrap("citation_accuracy", citation_accuracy),
    _wrap("has_disclaimer", has_disclaimer),
    _wrap("zero_citation", zero_citation),
    _wrap("retrieval_hit@5", retrieval_hit, True),
    _wrap("mrr", reciprocal_rank, True),
    _wrap("cites_gold_section", cites_gold_section, True),
]


def make_faithfulness_judge(llm, docstore):
    """Optional LLM-as-judge: is every claim in the answer supported by the retrieved sections? (0..1)"""
    def judge(run, example):
        outputs = run.outputs or {}
        context = "\n\n".join(f"[{i}] {docstore.get(i).text[:1500]}" for i in outputs.get("context_ids", [])[:6]
                              if docstore.get(i))
        if not outputs.get("answer") or not context:
            return {"key": "faithfulness", "score": 0.0}
        prompt = ("You are a strict legal fact-checker. Using ONLY the CONTEXT, decide whether every factual claim "
                  "in the ANSWER is supported. Reply with one number between 0 and 1 (1 = fully supported).\n\n"
                  f"CONTEXT:\n{context}\n\nANSWER:\n{outputs['answer']}")
        reply = llm.invoke(prompt)
        match = re.search(r"\d(?:\.\d+)?", str(reply.content))
        return {"key": "faithfulness", "score": min(1.0, float(match.group())) if match else 0.0}
    return judge
