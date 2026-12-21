"""HybridRetriever = BM25 + dense (Pinecone) + fusion (+ re-ranker).

Search runs for EVERY query variant (original, rewritten, paraphrases) and for the HyDE text;
all result lists are fused together in one go.
If Pinecone is down we keep going with BM25 only and say so in `warnings` (graceful degradation).
"""
import logging
from concurrent.futures import ThreadPoolExecutor

from app.config import PipelineConfig
from retrieval.bm25 import BM25Index, bm25_search
from retrieval.docstore import DocStore
from retrieval.filters import SearchFilters
from retrieval.fusion import rrf_fusion, weighted_fusion
from retrieval.pinecone_store import PineconeStore, dense_search
from retrieval.reranker import Reranker, apply_cutoff, rerank
from retrieval.types import Candidate, Hit, RetrievalResult

log = logging.getLogger("retrieval")


class HybridRetriever:
    def __init__(self, docstore: DocStore, bm25: BM25Index, dense: PineconeStore | None, reranker: Reranker | None):
        self.docstore, self.bm25, self.dense, self.reranker = docstore, bm25, dense, reranker

    def retrieve(self, queries: list[str], hyde_text: str | None, filters: SearchFilters,
                 cfg: PipelineConfig) -> RetrievalResult:
        bm25_lists: list[list[Hit]] = []
        dense_lists: list[list[Hit]] = []
        warnings: list[str] = []

        if cfg.use_bm25:
            for q in queries:
                bm25_lists.append(bm25_search(self.bm25, q, cfg.retrieve_k, filters))

        if cfg.use_dense and self.dense is not None:
            try:
                jobs = [(q, False) for q in queries] + ([(hyde_text, True)] if hyde_text else [])
                if len(jobs) > 1:                       # query variants are independent: run them concurrently
                    with ThreadPoolExecutor(max_workers=min(4, len(jobs))) as pool:
                        dense_lists = list(pool.map(
                            lambda j: dense_search(self.dense, j[0], cfg.retrieve_k, filters, j[1]), jobs))
                else:
                    dense_lists = [dense_search(self.dense, q, cfg.retrieve_k, filters, h) for q, h in jobs]
            except Exception as exc:
                log.warning("dense search failed, using BM25 only: %s", exc)
                warnings.append("dense_unavailable")
                dense_lists = []

        if cfg.fusion == "weighted" and bm25_lists and dense_lists:
            fused = weighted_fusion(bm25_lists, dense_lists, cfg.alpha)
        else:
            fused = rrf_fusion(bm25_lists + dense_lists, cfg.rrf_k)

        flat = lambda lists: [h for hits in lists for h in hits]
        return RetrievalResult(fused[:cfg.retrieve_k], flat(bm25_lists), flat(dense_lists), warnings)

    def rerank(self, query: str, candidates: list[Candidate], cfg: PipelineConfig) -> list[Candidate]:
        if cfg.use_rerank and self.reranker is not None and candidates:
            ranked = rerank(self.reranker, query, candidates[:cfg.rerank_candidates], self.docstore,
                            cfg.final_k, max_chars=cfg.rerank_chars)
            return apply_cutoff(ranked, cfg.rerank_margin, cfg.min_context)
        return candidates[:cfg.final_k]
