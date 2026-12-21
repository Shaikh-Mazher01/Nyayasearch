"""Cross-encoder re-ranking. Retrieval is fast but rough. The cross-encoder reads
(question, section) TOGETHER and gives a much better relevance score.
We run it only on the fused top N (config.rerank_candidates), never on the whole corpus: on CPU this step
was the biggest retrieval cost (~4 s per question for 20 candidates), so its input is kept small and its scores cached.
"""
import hashlib

from observability.tracing import traced
from retrieval.docstore import DocStore
from retrieval.types import Candidate


class Reranker:
    def __init__(self, model_name: str, kv=None):
        self.model_name = model_name
        self.kv = kv                      # optional cache.KVCache: (query, text) -> score
        self._model = None

    @property
    def model(self):
        if self._model is None:
            from sentence_transformers import CrossEncoder
            self._model = CrossEncoder(self.model_name)
        return self._model

    def score(self, pairs: list[tuple[str, str]]) -> list[float]:
        return [float(x) for x in self.model.predict(pairs)]


def score_pairs(reranker, pairs: list[tuple[str, str]]) -> list[float]:
    """Scores (query, text) pairs, reading and filling the score cache when the reranker has one."""
    kv = getattr(reranker, "kv", None)
    if kv is None or not kv.enabled:
        return reranker.score(pairs)
    name = getattr(reranker, "model_name", "reranker")
    keys = [kv.key("rerank", name, q, hashlib.sha1(t.encode("utf-8")).hexdigest()) for q, t in pairs]
    scores = [kv.get(k) for k in keys]
    todo = [i for i, v in enumerate(scores) if v is None]
    if todo:
        fresh = reranker.score([pairs[i] for i in todo])
        for i, v in zip(todo, fresh):
            scores[i] = v
            kv.set(keys[i], v)
    return scores


def apply_cutoff(ranked: list[Candidate], margin: float | None, min_keep: int) -> list[Candidate]:
    """Keep the best `min_keep` sections, plus any other within `margin` points of the best score.
    Stops weak filler (an unrelated extortion section for a stalking question) from reaching the answer model."""
    if margin is None or not ranked or ranked[0].rerank_score is None:
        return ranked
    floor = ranked[0].rerank_score - margin
    return [c for i, c in enumerate(ranked) if i < min_keep or (c.rerank_score is not None and c.rerank_score >= floor)]


@traced("rerank", run_type="chain")
def rerank(reranker, query: str, candidates: list[Candidate], docstore: DocStore, top_n: int,
           max_chars: int = 1800) -> list[Candidate]:
    if not candidates:
        return []
    texts = []
    for c in candidates:
        s = docstore.get(c.section_id)
        texts.append(f"{s.act_name} Section {s.section_no} {s.title}. {s.text[:max_chars]}")
    scores = score_pairs(reranker, [(query, t) for t in texts])
    for c, sc in zip(candidates, scores):
        c.rerank_score = sc
    return sorted(candidates, key=lambda c: c.rerank_score, reverse=True)[:top_n]
