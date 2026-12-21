"""Fusion: merge several ranked lists into one.

RRF (default):  score(doc) = sum over lists of 1 / (k + rank)      rank starts at 1
   Uses only the rank, so BM25 scores (like 12.4) and cosine scores (like 0.71)
   never have to be compared directly. That is why it is the safe baseline.

Weighted (experiment):  alpha * dense_score + (1 - alpha) * bm25_score
   Both scores are first scaled to 0..1 (min-max). alpha is tuned on the golden set.
"""
from observability.tracing import traced
from retrieval.types import Candidate, Hit


def _add_sources(cands: dict[str, Candidate], hits: list[Hit]) -> None:
    for h in hits:
        c = cands.setdefault(h.section_id, Candidate(h.section_id, 0.0))
        if h.source not in c.sources:
            c.sources.append(h.source)


@traced("rrf", run_type="chain")
def rrf_fusion(result_lists: list[list[Hit]], k: int = 60) -> list[Candidate]:
    cands: dict[str, Candidate] = {}
    for hits in result_lists:
        _add_sources(cands, hits)
        for rank, h in enumerate(hits, start=1):
            cands[h.section_id].score += 1.0 / (k + rank)
    return sorted(cands.values(), key=lambda c: c.score, reverse=True)


def _best_scores(lists: list[list[Hit]]) -> dict[str, float]:
    """Highest score a section got in any of these lists, scaled to 0..1."""
    best: dict[str, float] = {}
    for hits in lists:
        if not hits:
            continue
        lo, hi = min(h.score for h in hits), max(h.score for h in hits)
        for h in hits:
            norm = (h.score - lo) / (hi - lo) if hi > lo else 1.0
            best[h.section_id] = max(best.get(h.section_id, 0.0), norm)
    return best


@traced("weighted_fusion", run_type="chain")
def weighted_fusion(bm25_lists: list[list[Hit]], dense_lists: list[list[Hit]], alpha: float) -> list[Candidate]:
    cands: dict[str, Candidate] = {}
    for hits in bm25_lists + dense_lists:
        _add_sources(cands, hits)
    bm, de = _best_scores(bm25_lists), _best_scores(dense_lists)
    for sid, c in cands.items():
        c.score = alpha * de.get(sid, 0.0) + (1 - alpha) * bm.get(sid, 0.0)
    return sorted(cands.values(), key=lambda c: c.score, reverse=True)
