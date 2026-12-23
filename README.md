# NyayaSearch

[![CI](https://github.com/Shaikh-Mazher01/Nyayasearch/actions/workflows/ci.yml/badge.svg)](https://github.com/Shaikh-Mazher01/Nyayasearch/actions/workflows/ci.yml)
![python](https://img.shields.io/badge/python-3.10%20%7C%203.11%20%7C%203.12-blue) ![license](https://img.shields.io/badge/license-MIT-green)

Ask questions about Indian law in **English, Hinglish or Hindi** and get short answers that are **grounded in the exact
text of the Acts, with section citations**. Covers the BNS, BNSS, BSA, IT Act, Consumer Protection Act, RTI Act and
Model Tenancy Act (1,368 sections), plus an IPC / CrPC / Evidence Act to BNS / BNSS / BSA crosswalk.

> **General information, not legal advice.** The old-to-new section mappings are machine-checked drafts: **none has been
> confirmed by a lawyer yet** (see [Data status](#data-status)). The UI and API label them that way.

**Stack:** FastAPI (async + SSE streaming) - LangGraph pipeline - hybrid retrieval (BM25 + dense, RRF) - cross-encoder
re-ranker - Groq LLMs - Pinecone *or* a local numpy index - LangSmith tracing - Streamlit UI - Docker.

---

## Quick start

```bash
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
cp .env.example .env                                   # add GROQ_API_KEY (Pinecone is optional, see below)
```

```bash
# Option A - no Pinecone account: vectors are kept in a local file
echo "VECTOR_BACKEND=local" >> .env
make index-local                       # embeds the 1,368 sections once (needs the embedding model download)
make run                               # API  -> http://localhost:8000/docs
make ui                                # UI   -> http://localhost:8501

# Option B - Pinecone
make ingest                            # parse PDFs in data/raw + embed + upload   (see "Adding or refreshing an Act")
```

`data/processed/sections.jsonl` and `data/statutes/provisions.jsonl` are already in the repo, so search and the
`/section`, `/map` and `/v1/*` endpoints work immediately. Only answering needs a Groq key.

```bash
python -m scripts.ask_cli "my landlord is not returning my deposit" --debug
python -m scripts.check_setup          # checks Groq, Pinecone, LangSmith and the models one by one
docker compose up --build              # API in a hardened container (read-only filesystem, no capabilities)
```

> **Models.** Groq shut down `llama-3.1-8b-instant` and `llama-3.3-70b-versatile` on 2026-08-16. Defaults are now
> `openai/gpt-oss-20b` (helpers) and `qwen/qwen3.8-27b` (answers, a *Preview* model on Groq). For production prefer
> `GROQ_MODEL_ANSWER=openai/gpt-oss-120b`. Check <https://console.groq.com/docs/models> if a call fails.

## How a question is answered

```mermaid
flowchart TD
    U[Question] --> G1[guard_input<br/>length, injection, unsafe, PII masking]
    G1 -- blocked --> R[refuse]
    G1 --> L[understand_language<br/>detect Hinglish/Hindi, translate, re-run guard]
    L -- blocked --> R
    L --> N[normalise<br/>"S. 420 IPC" -> Section 420 Indian Penal Code<br/>old->new and new->old crosswalk notes]
    N --> RT{router}
    RT -- lookup --> LK[exact section fetch]
    RT -- mapping --> MP[crosswalk sections]
    RT -- situational --> E[rewrite + HyDE + multi-query]
    RT -- refused --> R
    E --> RE[BM25 + dense -> RRF] --> RR[cross-encoder rerank]
    RR -- weak scores, once --> C[corrective rewrite] --> RE
    RR --> GEN
    LK --> GEN[generate<br/>strict citation prompt]
    MP --> GEN
    GEN --> G2[guard_output<br/>citation check + claim check + disclaimer]
    G2 --> A[answer + citations + run_id]
    R --> A
```

* **Fast paths.** "What is Section 318 of BNS?" (lookup) and "IPC 420 now?" / "BNS 318 replaced which IPC section?"
  (mapping) skip search entirely; if they find nothing they fall back to the full search path.
* **Output guard.** Every `[BNS-318]` in an answer must be a section that was actually retrieved; invented ones are
  removed; an answer with no valid citation is replaced by a safe "could not find" message.
* **Claim check** (`legal/claims.py`) goes sentence by sentence: numbers and durations must appear in the cited text, key
  legal words must be there, a *negated* claim needs a negation in the source, and "IPC 420 is now BNS 318(4)" must
  match the crosswalk notes. For **Hindi/Hinglish** answers (which cannot be word-matched to English statute text)
  only the language-independent checks run (valid citation, numbers) and the sentence is flagged
  `claim_check_limited_language`. It is a *support check*, not a proof of legal correctness: it will not catch a
  fluent sentence that is wrong in a way that reuses the statute's own words.
* **Streaming** sends only the guarded `final` answer by default. Set `STREAM_DRAFT_TOKENS=true` to also stream
  unchecked draft tokens (each marked `"draft": true`).

## API

| Endpoint | Purpose |
|---|---|
| `POST /ask` | Answer + citations + `run_id` (+ `debug`) |
| `POST /ask/stream` | Server-Sent Events: `meta -> step* -> final` (`token` events only with `STREAM_DRAFT_TOKENS=true`) |
| `GET /section/{act}/{no}` | Section text, no LLM |
| `GET /map/{ipc\|crpc\|iea}/{no}` | Old law -> new law (`/map/ipc/420` -> BNS 318(4)) |
| `GET /acts` | Indexed Acts and section counts |
| `POST /feedback` | Thumbs up/down attached to the LangSmith trace |
| `GET /v1/provisions`, `/v1/crosswalk*`, `/v1/compare/...`, `/v1/regime`, `/v1/scenario`, `/v1/review/queue` | Research API (provisions, crosswalk with verification status, old/new comparison, review queue) |
| `GET /health`, `/health/live`, `/health/ready` | Liveness / readiness (local checks only) |
| `POST /ingest` (admin), `GET /metrics` (admin) | Upload an Act PDF; counters, p50/p95 latency, zero-citation rate, cache hit rate |

Admin routes need `X-API-Key: <ADMIN_API_KEY>` (placeholder or short keys are refused). Set `API_KEYS=key1,key2` to
protect `/ask`, `/ask/stream` and `/v1/*` too (open when empty).

## Configuration

Everything is an environment variable (see [`.env.example`](.env.example)); pipeline techniques are flags in
`app/config.py -> PipelineConfig` so an ablation is a config change.

| Variable | Default | Meaning |
|---|---|---|
| `GROQ_API_KEY`, `GROQ_MODEL_FAST`, `GROQ_MODEL_ANSWER` | - | LLM access and models |
| `VECTOR_BACKEND` | `pinecone` | `local` = numpy index on disk (fine for ~1.4k sections) |
| `API_KEYS` | empty | Comma-separated keys for `/ask`, `/v1/*`; empty = open |
| `ADMIN_API_KEY` | empty | Required for `/ingest`, `/metrics` (>= 16 chars, not a placeholder) |
| `RATE_LIMIT_PER_MINUTE` | 30 | Per client, in memory (single instance) |
| `TRUSTED_PROXY_HEADER`, `TRUSTED_PROXY_HOPS` | empty, 1 | Behind your own proxy only: the client is the Nth address **from the right** |
| `REQUEST_DEADLINE_S` | 45 | Hard time limit per question (also applies to streaming) |
| `CACHE_MODE` | `full` | `off` / `llm` / `full`, see [docs/CACHING.md](docs/CACHING.md) |
| `ALLOW_CONFIG_OVERRIDES` | false | Evaluation only: lets a request change pipeline flags and bypass the cache |
| `STREAM_DRAFT_TOKENS` | false | Stream unchecked draft tokens |
| `MAX_UPLOAD_MB` | 120 | `/ingest` PDF size limit |

## Safety and privacy

* **Input guard:** length limit, prompt-injection phrases (re-checked after Hinglish/Hindi translation), clear requests
  for help committing a crime, and **PII masking** (Aadhaar with checksum or an "Aadhaar" keyword, PAN, phone, email, UPI id)
  *before* anything reaches the LLM, the cache or a trace.
* **Untrusted text:** statute text and uploaded PDFs are treated as data: PDFs are scanned at ingest and suspicious
  sections quarantined; links and images are stripped from answers.
* **API hardening:** per-client rate limit, request-size limits that cannot be bypassed with chunked bodies, security
  headers, constant-time key comparison, one ingest at a time, rollback if vector indexing fails.
* **Refusals:** out-of-scope questions and "will I win my case?" get a refusal with a legal-aid pointer
  (NALSA, nalsa.gov.in). "How do I file a case?" is answered (it asks for procedure, not a prediction).

## Evaluation

```bash
make test            # 348 tests, no network or keys needed (~7 s), CI enforces >= 75% coverage (81% today)
make bench           # offline benchmark: rule-based reference system, 106 questions
make bench-api       # full pipeline against a running API (needs Groq; server with ALLOW_CONFIG_OVERRIDES=true)
python -m eval.run_ablation            # retrieval ablation: dense / BM25 / hybrid / +rerank / +enhancement
```

The benchmark ([`eval/benchmark/`](eval/benchmark)) has 106 questions in 10 categories and is scored by
deterministic rubrics (no LLM judge). **All gold answers are author-drafted and still pending legal review**, so treat
scores as an engineering regression signal, not a legal accuracy claim. Service outages are reported as
*infrastructure failures* and are never counted as wrong answers.

Last measured full-pipeline run (2026-12-21, **before** the v2.1 validator and reverse-mapping fixes):

| | correct | note |
|---|---|---|
| All items | 51 / 106 = 48.1% | 10 answers were Groq outages ("service unavailable") |
| Excluding outages | 51 / 96 = 53.1% | |
| exact lookup / subsection lookup | 13/15, 9/12 | |
| old -> new mapping / reverse mapping | 7/19, 1/11 | the two weak spots that v2.1 targets |
| Latency | median 7.5 s, p95 22.6 s | |

The rule-based reference scores 70/106 (66%) offline, but its patterns were written against this benchmark's phrasing,
so it is an upper bound for rules, not a fair competitor. **Re-run `make bench-api` to measure v2.1**; see
[CHANGELOG.md](CHANGELOG.md) for what changed and [`eval/benchmark/results/REPORT.md`](eval/benchmark/results/REPORT.md)
for the generated report.

## Data status

| | |
|---|---|
| Sections indexed | BNSS 531, BNS 358, BSA 170, ITA 124, CPA 107, MTA 47, RTI 31 (as on dates in the parsed PDFs) |
| Crosswalk entries | 394 (IPC 212, CrPC 87, Evidence Act 93, new provisions 2) |
| Verification | **0 human-verified**, 168 machine-checked, 226 unverified. Machine-checked means the new-law side exists and the headings look alike: *not* legal verification |
| Status | 142 direct equivalent, 29 modified, 219 `not_yet_verified`, 2 no direct equivalent, 2 new provision |
| OCR | 406 automatic text corrections are logged in `data/review/ocr_corrections.jsonl`, pending review |

To raise these numbers a reviewer must sign off entries against the official text:
`make review-pack` exports a CSV, the decision goes into `data/review/crosswalk_reviews.jsonl`,
`make check-reviews` validates it. Details: [docs/DATA_VERIFICATION.md](docs/DATA_VERIFICATION.md).

## Adding or refreshing an Act

```bash
python -m ingestion.run_ingest --acts BNS RTI          # from PDFs in data/raw (names in ingestion/acts_registry.py)
curl -H "X-API-Key: $ADMIN_API_KEY" -F file=@act.pdf -F short=XYZ -F act_name="..." -F year=2024 \
     -F replace=true http://localhost:8000/ingest      # replace=true backs up sections.jsonl and clears the old vectors
```

The source PDFs are not stored in the repository (`data/raw/*.pdf` is git-ignored); download them from
[India Code](https://www.indiacode.nic.in). The IPC-BNS comparison PDF is large and half scanned.

## Known limitations

* Mappings are unreviewed (above). Old-law (IPC/CrPC/Evidence Act) *text* is not ingested, so "did the punishment
  change?" is answered only from reviewed change facts, otherwise the answer says it cannot be determined.
* Case law, amendments after the PDF dates, and the Constitution are not indexed.
* Claim check is lexical (see above); Hindi/Hinglish answers get fewer checks than English ones.
* Rate limiting and caches are per process; run one instance, or move them to Redis before scaling out.
* `chapter` metadata is not extracted. No conversation memory (`session_id` is only a trace tag).
* Latency is dominated by 3-5 LLM calls (median ~7.5 s measured on Groq).

## Repository map

```
app/            FastAPI app: routes, middleware, security, settings (+ PipelineConfig feature flags)
graph/          LangGraph pipeline: nodes, builder (the map), pipeline (run ids, streaming, caching, deadline)
enhancement/    citation normaliser, IPC<->BNS mapping, Hinglish, query rewriting, router
retrieval/      docstore, BM25, embeddings, Pinecone + local store, RRF fusion, re-ranker
guardrails/     input guard (PII, injection), output guard (citations), untrusted-text defences
legal/          statutes, crosswalk v2, claim validator, comparison, review log
cache/          KV cache, semantic cache, manager      llm/  Groq clients + prompts
ingestion/      PDF -> sections          scripts/  CLI tools (setup check, review packet, index build ...)
eval/           benchmark (106 q), golden set, ablation, RAGAS, LangSmith experiments
ui/             Streamlit chat + research pages      tests/  348 offline tests      docs/  see below
```

**See the difference for yourself (offline, no keys):** `python -m scripts.demo_offline --pause` walks through every guard and
a whole pipeline run; [docs/VERSION_COMPARISON.md](docs/VERSION_COMPARISON.md) shows v2.0 vs v2.1 on 18 real probes
(5/18 -> 18/18), generated by `scripts/version_probe.py` + `scripts/compare_versions.py`.

Docs: [WALKTHROUGH](docs/WALKTHROUGH.md) (read the code in this order) - [CACHING](docs/CACHING.md) -
[LANGSMITH](docs/LANGSMITH.md) (tracing, alerts) - [DATA_VERIFICATION](docs/DATA_VERIFICATION.md) -
[CHANGELOG](CHANGELOG.md).

## License

Code: [MIT](LICENSE). The statute texts in `data/` are public Government of India documents, included for convenience;
they are not an official source. Always check the official text before relying on anything here.
