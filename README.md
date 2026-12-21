# ⚖️ NyayaSearch - Indian Legal & Policy Assistant

Ask legal questions in plain English or Hinglish and get answers **grounded in exact sections of Indian Acts, with citations**.
Built with: **Hybrid search (BM25 + Pinecone) · RRF · cross-encoder re-ranker ·
LangGraph agent · Groq LLMs · LangSmith tracing/evaluation/feedback · FastAPI (async + streaming) · guardrails · middleware · Docker**.

> General information, **not legal advice**. Every answer says so.

---

## 1. Architecture

```mermaid
flowchart TD
    U[User question] --> G1[guard_input<br/>length, injection, unsafe, PII masking]
    G1 -- blocked --> R[refuse]
    G1 --> L[understand_language<br/>detect Hinglish -> translate]
    L --> N[normalise<br/>citation normaliser + IPC→BNS mapper]
    N --> RT{router}
    RT -- lookup --> LK[lookup<br/>exact section fetch]
    RT -- mapping --> MP[mapping<br/>old law → new law]
    RT -- situational --> E[enhance<br/>rewrite ‖ HyDE ‖ multi-query]
    RT -- refused --> R
    E --> RE[retrieve<br/>BM25 + Pinecone → RRF]
    RE --> RR[rerank<br/>cross-encoder]
    RR -- weak scores, once --> C[corrective rewrite] --> RE
    RR --> GEN
    LK --> GEN[generate<br/>Groq, strict citation prompt]
    MP --> GEN
    GEN --> G2[guard_output<br/>remove fake citations, disclaimer]
    G2 --> A[Answer + citations + run_id]
    R --> A
```

Each box is a LangGraph node and a child run in LangSmith. `lookup`/`mapping` are the fast paths (no search, one LLM call);
if they find nothing they fall back to the full `situational` path.

**Storage:** vectors in **Pinecone**; full section text in `data/processed/sections.jsonl` (the *docstore*); BM25 is built in memory from it at startup.

## 2. Folder structure

```
nyayasearch/
├── app/            FastAPI: main.py (factory) · config.py (settings + feature flags) · schemas.py · deps.py
│   │               middleware.py (request-id, rate limit, body limit) · security.py (admin key)
│   └── routes/     ask · sections (lookup + map + acts) · feedback · ingest · health (+ metrics)
├── cache/      
├── data/           raw/ (your PDFs) · processed/sections.jsonl · mappings/section_map.json
├── docs/           WALKTHROUGH.md (read the code in this order) · LANGSMITH.md      
├── enhancement/    citation_normaliser · section_mapper · ipc_bns_mapper · hinglish · rewriters (rewrite, HyDE, multi-query) · router
├── eval/           golden_questions.jsonl (100) · metrics · variants · run_ablation · evaluators · langsmith_experiments · monitor
├── experiments/           
├── graph/          state · nodes · builder (the pipeline map) · pipeline (run_id, tags, streaming)
├── guardrails/     input_guard · output_guard
├── ingestion/      pdf_reader · section_parser (2 layouts) · acts_registry · run_ingest (CLI)
├── legal/    
├── llm/            groq (2 model sizes) · prompts (every prompt in one file)
├── observability/  tracing (LangSmith helpers) · feedback · metrics · logging (JSON)
├── retrieval/      docstore · bm25 · embeddings · chunking · pinecone_store · fusion (RRF, weighted) · reranker · hybrid
├── scripts/        check_setup.py · ask_cli.py
├── tests/          62 tests, no network needed
└── ui/             Streamlit chat with streaming + thumbs up/down
```

## 3. Quick start

```bash
python -m venv .venv
.venv\Scripts\activate            # Windows      (Mac/Linux: source .venv/bin/activate)
pip install -r requirements-dev.txt
copy .env.example .env             # Mac/Linux: cp .env.example .env     then fill in the keys
```

```bash
python -m ingestion.run_ingest --parse-only   # PDFs in data/raw -> data/processed/sections.jsonl  (no keys needed)
python -m scripts.check_setup                 # checks Groq, Pinecone, LangSmith, embedding model one by one
python -m ingestion.run_ingest                # same + embeds and uploads vectors to Pinecone (creates the index)
uvicorn app.main:app --reload                 # API -> http://localhost:8000/docs
streamlit run ui/streamlit_app.py             # optional UI -> http://localhost:8501
python -m pytest -q                           # 62 tests
python -m scripts.ask_cli "my landlord is not returning my deposit" --debug
```

PDF file names expected in `data/raw/` (see `ingestion/acts_registry.py`):
`bns_2023.pdf bnss_2023.pdf bsa_2023.pdf cpa_2019.pdf it_act_2000.pdf rti_2005.pdf mta_2021.pdf` (+ `ipc_bns_comparison.pdf`, not parsed yet).
Missing files are skipped with a warning. Docker: `docker compose up --build`.

## 4. API

| Endpoint | Purpose |
|---|---|
| `POST /ask` | Answer + citations + `run_id` (+ `debug` when asked) |
| `POST /ask/stream` | Server-Sent Events: `meta → step* → token* → final` (replace streamed text with `final.answer`) |
| `GET /section/{act}/{no}` | Direct section lookup, no LLM |
| `GET /map/{ipc\|crpc\|iea}/{no}` | Old law → new law (`/map/ipc/420` → BNS 318) |
| `POST /ingest` 🔒 | Upload an Act PDF: parse → BM25 + Pinecone |
| `POST /feedback` | Thumbs up/down → LangSmith (`create_feedback(run_id, ...)`) |
| `GET /acts` · `GET /health` · `GET /metrics` 🔒 | Indexed Acts · liveness/readiness · counters, zero-citation rate, p50/p95 |

🔒 = header `X-API-Key: <ADMIN_API_KEY>`; if the key is not configured these routes are locked.

## 5. Techniques and their on/off switches (`app/config.py → PipelineConfig`)

Every technique is one flag, so an ablation run is a config change, not a code change (`--off hyde rewrite` in `ask_cli`, `config_overrides` in the API).

| Flag | Technique | File |
|---|---|---|
| `use_citation_normaliser` | "S. 420 IPC" → "Section 420 Indian Penal Code" | `enhancement/citation_normaliser.py` |
| `use_ipc_mapper` | IPC/CrPC/IEA → BNS/BNSS/BSA, searched together | `enhancement/ipc_bns_mapper.py`, `data/mappings/section_map.json` |
| `use_rewrite` | lay → legal wording (LLM) | `enhancement/rewriters.py` |
| `use_hyde` | embed a hypothetical statute paragraph | `enhancement/rewriters.py` |
| `use_multi_query` | 3 paraphrases, fused with RRF | `enhancement/rewriters.py` |
| `use_router` | lookup / mapping / situational / refused | `enhancement/router.py` |
| `use_hinglish` | detect + translate, answer in the user's language | `enhancement/hinglish.py` |
| `use_corrective_retry` | weak re-rank scores → rewrite and search once more | `graph/builder.py` |
| `use_bm25` · `use_dense` · `fusion` (`rrf`/`weighted`) · `use_rerank` | the hybrid retrieval stack | `retrieval/` |

## 6. Where each handbook requirement lives

| Handbook requirement | Done in |
|---|---|
| Section-aware chunking, metadata (act, section, chapter*, year, old equivalent) | `ingestion/section_parser.py`, `ingestion/models.py` |
| BM25 + dense + RRF (+ weighted experiment) + cross-encoder + metadata filters | `retrieval/*`, `retrieval/filters.py` |
| 6 query enhancements for Project 1 (normaliser+IPC→BNS, rewrite, HyDE, multi-query, router, Hinglish) | `enhancement/*` |
| FastAPI: Pydantic, async, streaming, `/docs`, all 5 Project-1 endpoints + `/health` | `app/` |
| LangGraph orchestration | `graph/` |
| LangSmith tracing, child runs named `citation_normaliser, ipc_bns_mapper, hyde, bm25_search, dense_search, rrf, rerank, llm_answer`, tags `route`/`language` | `observability/tracing.py`, `graph/pipeline.py` |
| Custom evaluator "citation accuracy", dataset of 100 (40/40/20), experiments per variant | `eval/evaluators.py`, `eval/golden_questions.jsonl`, `eval/langsmith_experiments.py` |
| Alert on answers with zero citations | `eval/monitor.py`, `docs/LANGSMITH.md`, `/metrics` |
| `/feedback` → `client.create_feedback(run_id, ...)` | `app/routes/feedback.py`, `observability/feedback.py` |
| Ablation table (dense / BM25 / hybrid / +rerank / +enhancement; quality, latency, cost) | `eval/run_ablation.py`, `eval/variants.py` |
| Dockerfile + docker-compose, `.env`, README with diagram | root files |
| Extras: guardrails, middleware, PII masking, rate limit, admin key, graceful degradation, JSON logs | `guardrails/`, `app/middleware.py`, `app/security.py` |

\* `chapter` is not extracted yet (needs tracking "CHAPTER X" lines) - see limitations.

## 7. Guardrails and middleware

* **Input guard** - length, control characters, prompt-injection phrases, clear crime-facilitation requests, **PII masking** (Aadhaar, PAN, phone, email) *before* anything reaches the LLM or a LangSmith trace.
* **Output guard** - every `[ID]` in an answer must be a section that was actually retrieved; fake ones are removed; no valid citation → safe "could not find" message; disclaimer always added; unretrieved section numbers are flagged.
* **Router refusals** - out-of-scope questions and "will I win my case?" get a safe answer with a legal-aid pointer.
* **Middleware** - request id + timing header, JSON access log, per-IP rate limit, request body limit, CORS. **Graceful degradation**: Pinecone down → BM25-only with a `dense_unavailable` flag; Groq down → friendly message.

## 8. Monitoring in LangSmith (what to show in the demo)

Open one trace of `nyayasearch_ask`: question → `guard_input` → `understand_language` → `normalise` (`citation_normaliser`, `ipc_bns_mapper`) → `router` → `enhance` (`query_rewriter`, `hyde`) → `retrieve` (`bm25_search`, `dense_search`, `rrf`) → `rerank` → `generate` (`llm_answer`) → `guard_output`, with latency and tokens per step.
Tags: `route:*`, `lang:*`, `flag:*`. Metadata: detected refs, number of queries, top re-rank score, `zero_citations`. Details and alert setup: `docs/LANGSMITH.md`.

## 9. Evaluation

```bash
python -m eval.build_golden                       # rebuild the 100-question golden set from the parsed data
python -m eval.run_ablation                       # 5 core rows (retrieval only, cheap)
python -m eval.run_ablation --all                 # + leave-one-out row for every technique
python -m eval.langsmith_experiments --retrieval-only    # dataset + one LangSmith experiment per variant
```

**Numbers I measured offline** on the real parsed Acts (BM25 only, no LLM, no Pinecone - the only part that can run without keys), hit@5 on the golden set:

| variant | exact | situational | mapping |
|---|---|---|---|
| BM25 only, no enhancement | 0.55 | 0.62 | 0.00 |
| + router + citation normaliser + IPC→BNS mapper | **1.00** | 0.62 | **1.00** |

Situational questions are expected to improve with dense search, HyDE, rewrite and the re-ranker - **those rows need your keys, run `eval.run_ablation` to get them.** The table is the project's core deliverable.

## 10. Honest notes and limitations

* **Tested here:** 62 unit/integration tests with fake LLMs/Pinecone/re-ranker (parser, normaliser, guardrails, router, whole graph, streaming, API, eval code), the parser on the real PDFs, and BM25 on the golden set. **Not tested here (no keys/network):** real Groq, Pinecone, LangSmith, the embedding model and the cross-encoder. Run `python -m scripts.check_setup` first.
* **BSA** is configured but its PDF was not available when this was built, so it is not in `sections.jsonl`. Put `bsa_2023.pdf` in `data/raw/` and re-run ingestion; check the section count (expected ~170, set in `acts_registry.py`).
* **Mapping table:** IPC→BNS (107) and CrPC→BNSS (28) were checked against section titles parsed from the PDFs. **Evidence Act→BSA (9) is NOT verified** and is flagged `verified: false`. Always confirm against the official table (`ipc_bns_comparison.pdf`, still unparsed - half its pages are scans).
* **Model Tenancy Act** is a *model law* template for states, not a central Act; its PDF has margin headings that remain inside chunk text.
* `chapter` metadata is not extracted. The Constitution ("Article 21") is detected but not indexed.
* `grade_threshold` (-2.0) for the corrective retry is a starting guess - tune it on your golden set.
* Rate limiting is in-memory (one instance). No chat memory across turns (`session_id` is only a trace tag).
* Groq model names change; check `console.groq.com/docs/models` if a call fails.
