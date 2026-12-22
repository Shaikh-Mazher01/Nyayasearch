# Caching

`CACHE_MODE` (default `full`) selects what is cached. Use `off` for honest latency numbers.

| Mode | What is cached |
|---|---|
| `off` | nothing |
| `llm` | LLM replies and re-ranker scores, keyed by SHA-256 of model + full prompt (safe: temperature is 0, errors are never stored) |
| `full` | the above + whole responses (exact cache) + semantic cache |

**Exact response cache:** same normalised question + same *scope*. The scope is a hash of the pipeline config, filters,
model names, a corpus fingerprint (section count and total text length, cached in `DocStore.fingerprint()`) and the digest
of the statute text + crosswalk + review state. Change a prompt, a model, a flag, the corpus or a mapping and old entries
simply stop matching.

**Semantic cache:** answers a paraphrase from a stored answer (embedding cosine >= 0.94, or Jaccard >= 0.85 with the
lexical backend). It is deliberately strict because legal answers are risky to reuse: same scope **and language**, only the
`situational` route, and **never** for a question that names a section (an embedding cannot tell "Section 318" from "319").

**Never cached:** answers with `llm_error`, `no_citation`, `no_context`, `invalid_citation_removed`,
`ungrounded_section_mention`, `abstained_unsupported`, removed claims, or no citations (`CacheManager.NOT_CACHEABLE_FLAGS`).

**Other facts:** entries live in `data/cache/*.sqlite` (git-ignored); TTL is 14 days (`CACHE_TTL_HOURS`); questions are
PII-masked before they are used as keys. Cache lookups run in a worker thread so they never block the event loop.
`make clean-cache` forgets everything. `use_cache: false` in a request bypasses the response caches **only** when the server
runs with `ALLOW_CONFIG_OVERRIDES=true` (benchmarks), so callers cannot raise your LLM bill.
