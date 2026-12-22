# Reading the code

A good order for a first read (about an hour):

1. **`app/config.py`**: `Settings` (environment) and `PipelineConfig` (one on/off flag per technique).
2. **`graph/builder.py`**: the pipeline as a diagram; then **`graph/nodes.py`** top to bottom, in the order a question travels.
3. **Understanding the question:** `guardrails/input_guard.py` -> `enhancement/hinglish.py` -> `enhancement/citation_normaliser.py`
   -> `enhancement/ipc_bns_mapper.py` (old->new **and** new->old) -> `enhancement/router.py`.
4. **Finding sections:** `retrieval/bm25.py`, `retrieval/pinecone_store.py` / `local_store.py`, `retrieval/fusion.py` (RRF),
   `retrieval/reranker.py`, `retrieval/hybrid.py`.
5. **Writing the answer:** `llm/prompts.py` (every prompt) -> `retrieval/context.py`.
6. **Checking the answer:** `guardrails/output_guard.py` (is every cited id real?) -> `legal/claims.py` (is every sentence
   supported by what it cites?). Tests: `tests/test_claims.py`, `tests/test_claims_multilingual.py`.
7. **Around it:** `graph/pipeline.py` (run ids, caching, deadline, streaming), `app/middleware.py`, `app/security.py`,
   `app/routes/ingest.py`.
8. **Data and trust:** `legal/crosswalk.py` (the verification ladder: unverified -> machine_checked -> human_verified),
   `legal/review.py`, `docs/DATA_VERIFICATION.md`.
9. **Measuring:** `eval/benchmark/` (scoring, systems, runner, report), `eval/run_ablation.py`.

Tests never touch the network: `tests/conftest.py` provides fake LLMs, a fake vector store and a fake re-ranker.
