from app.config import PipelineConfig
from cache import KVCache
from retrieval.bm25 import BM25Index
from retrieval.docstore import DocStore
from retrieval.hybrid import HybridRetriever
from retrieval.reranker import apply_cutoff, score_pairs
from retrieval.types import Candidate
from tests.conftest import FakeReranker, make_sections


def cands(*scores):
    return [Candidate(f"S-{i}", 0.0, [], s) for i, s in enumerate(scores)]


def test_cutoff_drops_weak_filler_but_keeps_the_minimum():
    ranked = cands(8.0, 6.5, 1.0, -4.0, -9.0, -10.0)
    kept = apply_cutoff(ranked, margin=6.0, min_keep=3)
    assert [c.section_id for c in kept] == ["S-0", "S-1", "S-2"]            # within 6 of the best (8.0 -> >= 2.0), plus 3 minimum
    assert len(apply_cutoff(cands(-5.0, -9.0, -10.0, -11.0), margin=2.0, min_keep=3)) == 3
    assert apply_cutoff(ranked, margin=None, min_keep=3) == ranked          # None = off (old behaviour)


class CountingReranker(FakeReranker):
    def __init__(self, kv):
        super().__init__()
        self.kv, self.model_name, self.scored = kv, "fake", 0

    def score(self, pairs):
        self.scored += len(pairs)
        return super().score(pairs)


def test_scores_are_cached_per_query_and_text():
    kv = KVCache()
    rr = CountingReranker(kv)
    pairs = [("q", "text one"), ("q", "text two")]
    first = score_pairs(rr, pairs)
    again = score_pairs(rr, pairs)
    assert first == again and rr.scored == 2
    score_pairs(rr, pairs + [("q", "text three")])
    assert rr.scored == 3                                                    # only the new pair was scored
    kv.enabled = False
    score_pairs(rr, pairs)
    assert rr.scored == 5                                                    # cache off = score everything again


def test_only_the_top_candidates_reach_the_cross_encoder():
    ds = DocStore(make_sections())
    rr = CountingReranker(KVCache())
    retriever = HybridRetriever(ds, BM25Index(ds.all()), None, rr)
    candidates = [Candidate(s.id, 1.0) for s in ds.all()]
    cfg = PipelineConfig(rerank_candidates=4, final_k=6, rerank_margin=None)
    out = retriever.rerank("cheating", candidates, cfg)
    assert rr.scored == 4 and len(out) == 4
