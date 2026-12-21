"""Retrieval metrics. `ranked` = section ids in the order we returned them, `gold` = correct ids."""
import math

from observability.stats import bootstrap_ci, percentile, wilson_interval  # noqa: F401  (re-exported for the eval scripts)


def recall_at_k(ranked: list[str], gold: list[str], k: int) -> float:
    """Share of gold sections found in the top k."""
    return len(set(ranked[:k]) & set(gold)) / len(gold) if gold else 0.0


def hit_rate_at_k(ranked: list[str], gold: list[str], k: int) -> float:
    """1 if ANY gold section is in the top k (what matters for 'did the user get a right answer')."""
    return 1.0 if set(ranked[:k]) & set(gold) else 0.0


def mrr(ranked: list[str], gold: list[str]) -> float:
    """1 / rank of the first gold section (0 if none)."""
    for rank, sid in enumerate(ranked, start=1):
        if sid in gold:
            return 1.0 / rank
    return 0.0


def ndcg_at_k(ranked: list[str], gold: list[str], k: int) -> float:
    dcg = sum(1.0 / math.log2(i + 2) for i, sid in enumerate(ranked[:k]) if sid in gold)
    ideal = sum(1.0 / math.log2(i + 2) for i in range(min(len(gold), k)))
    return dcg / ideal if ideal else 0.0
