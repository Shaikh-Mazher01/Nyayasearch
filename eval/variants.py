"""The pipeline variants we compare. Each one is just a dict of PipelineConfig flags - no code changes."""

NO_ENHANCEMENT = dict(use_router=False, use_citation_normaliser=False, use_ipc_mapper=False, use_hinglish=False,
                      use_rewrite=False, use_hyde=False, use_multi_query=False, use_corrective_retry=False)

# The five rows the handbook asks for
CORE = {
    "1_dense_only": dict(NO_ENHANCEMENT, use_bm25=False, use_dense=True, use_rerank=False),
    "2_bm25_only": dict(NO_ENHANCEMENT, use_bm25=True, use_dense=False, use_rerank=False),
    "3_hybrid_rrf": dict(NO_ENHANCEMENT, use_bm25=True, use_dense=True, use_rerank=False),
    "4_hybrid_rerank": dict(NO_ENHANCEMENT, use_bm25=True, use_dense=True, use_rerank=True),
    "5_hybrid_rerank_enhanced": dict(),                       # defaults = everything on (multi-query off)
}

# What each single technique is worth: take the full pipeline and switch ONE thing
LEAVE_ONE_OUT = {
    "full_minus_router": dict(use_router=False),
    "full_minus_normaliser": dict(use_citation_normaliser=False, use_ipc_mapper=False),
    "full_minus_ipc_mapper": dict(use_ipc_mapper=False),
    "full_minus_hinglish": dict(use_hinglish=False),
    "full_minus_rewrite": dict(use_rewrite=False),
    "full_minus_hyde": dict(use_hyde=False),
    "full_minus_corrective": dict(use_corrective_retry=False),
    "full_plus_multi_query": dict(use_multi_query=True),
    "full_weighted_fusion_a05": dict(fusion="weighted", alpha=0.5),
    "full_weighted_fusion_a07": dict(fusion="weighted", alpha=0.7),
}

# Rows that answer concrete design questions. Not part of the handbook's five - run with --all or --only <name>.
EXTRA = {
    # "vectorless": keeps everything except dense search (no embeddings, no Pinecone). Measures what dense is worth.
    "extra_vectorless_rerank_enhanced": dict(use_dense=False),
    "extra_vectorless_enhanced_no_rerank": dict(use_dense=False, use_rerank=False),
    # re-ranker cost/quality: the old setting (20 candidates, 1800 chars) against the new default (12, 1200)
    "extra_rerank_20x1800": dict(rerank_candidates=20, rerank_chars=1800),
    # does the relevance cutoff help or hurt? (None = old behaviour: always give the model 6 sections)
    "extra_no_rerank_cutoff": dict(rerank_margin=None, min_context=6),
}

ALL = {**CORE, **LEAVE_ONE_OUT, **EXTRA}


def llm_helper_calls(cfg: dict) -> int:
    """Rough cost proxy: how many extra LLM calls a situational query makes before the final answer."""
    full = dict(use_hinglish=True, use_rewrite=True, use_hyde=True, use_multi_query=False)
    merged = {**full, **cfg}
    return sum(bool(merged.get(k)) for k in ("use_rewrite", "use_hyde", "use_multi_query")) + bool(merged.get("use_router"))
