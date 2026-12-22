# LangSmith: tracing, feedback, alerts

Set `LANGSMITH_TRACING=true`, `LANGSMITH_API_KEY` and a project name (`LANGSMITH_PROJECT=nyayasearch-dev`, one per environment).

**What you see.** One root run `nyayasearch_ask` per question with child runs for each step:
`guard_input` -> `understand_language` -> `normalise` (`citation_normaliser`, `ipc_bns_mapper`, `bns_ipc_reverse_mapper`) ->
`router` -> `enhance` (`query_rewriter`, `hyde`) -> `retrieve` (`bm25_search`, `dense_search`, `rrf`) -> `rerank` ->
`generate` -> `guard_output`.

**Tags** on the root run: `route:*`, `lang:*`, `flag:*` (e.g. `flag:corrective_retry`, `flag:claim_check_limited_language`) and
`status:degraded` when the answer model failed. **Metadata:** `route`, `route_reason`, `language`, `detected_refs`, `num_queries`,
`top_rerank_score`, `num_citations`, `zero_citations`, `corrective_retry`, `degraded`. PII is masked before anything is traced.

**Feedback.** `POST /feedback` with the `run_id` from `/ask` attaches a thumbs up/down (`user_helpful`, `wrong_section`,
`unclear_answer`) to that trace and also keeps a local copy in `data/processed/feedback.jsonl`.

**Alerts.**
* In LangSmith: add an automation on `nyayasearch_ask` runs where metadata `zero_citations = true` and alert when the rate
  over an hour passes your threshold (a rising rate usually means the index, a model name or the prompt broke).
* From cron / CI: `python -m eval.monitor --hours 24 --max-zero-citation-rate 0.05` prints the numbers and exits with
  code 1 when the rate is too high.

**Experiments.** `python -m eval.langsmith_experiments --retrieval-only` uploads the golden set and runs one experiment per
pipeline variant (see `eval/variants.py`).
