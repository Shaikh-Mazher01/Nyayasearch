# Changelog

## 2.1.0 (2026-12-22)

A quality, safety and repository-hygiene release. The live benchmark has not been re-run for this version: run
`make bench-api` with a Groq key to measure it (the previous full-pipeline score was 51/106, see README).

### Answer quality
* **Claim validator no longer deletes correct Hindi and Hinglish answers.** It used English word overlap, so every
  Devanagari answer scored 0% and was replaced by "could not find". Non-English answers now get language-independent checks
  (valid citation, numbers and durations, Devanagari digits and Hindi number words) and are flagged
  `claim_check_limited_language`.
* **Mapping sentences survive.** "IPC 420 is now BNS 318(4)" is checked against the crosswalk notes instead of the statute
  text, so the sentence that answers an old-to-new question is no longer stripped (old-to-new scored 7/19). A wrong mapping is rejected.
* **Reversed meaning is caught.** A negated claim ("murder is *not* punishable with death") needs a negation in the cited text.
* **New -> old mapping.** "BNS 318 replaced which IPC section?" has its own route and crosswalk notes (reverse mapping scored 1/11).
* "Should I file a case?" is answered instead of refused as case strategy.

### Security and robustness
* Rate limiter no longer trusts the left-most `X-Forwarded-For` entry (spoofable): the client is the Nth address from the
  right (`TRUSTED_PROXY_HOPS`).
* `/ask`, `/ask/stream` accept the optional `API_KEYS` protection.
* `/ask/stream` sends only the guarded final answer by default; draft tokens are opt-in and flagged. The stream now has the same
  deadline as `/ask`.
* PII: 12-digit order numbers are no longer masked as Aadhaar (Verhoeff checksum, or an "Aadhaar" keyword).
* Injection and crime-request checks are re-run on the Hinglish/Hindi translation; "ignore all your previous instructions" is blocked.
* Ingest: one at a time, vectors of a replaced Act are deleted, text is rolled back if vector indexing fails, upload limit is configurable.
* Cache lookups no longer block the event loop; the cache scope no longer rescans the corpus on every request.

### Evaluation
* Service outages (Groq 429s etc.) are reported as infrastructure failures, retried with backoff, and never scored as wrong answers.
  Older result files are re-read the same way by the report (51/106 = 48.1% becomes 51/96 = 53.1% excluding 10 outages).
* The benchmark client's `use_cache: false` is now a real request field (honoured only with `ALLOW_CONFIG_OVERRIDES=true`).
* Report is written as UTF-8 (`--out`); duplicate result files removed.

### Repository
* Removed the 97 MB `nyayasearch-clean.zip`, a `.bak` file and an empty `graph.png`; history starts clean.
* Added LICENSE (MIT), CI (lint, tests with coverage gate, benchmark validation, Docker build), `requirements-ci.txt`,
  stricter ruff rules, the missing docs, and `make review-pack` / `make check-reviews` for legal review.
* Corrected `.env.example` (Groq retired the old default models) and the README (it was out of date).
* Streaming deadline works on Python 3.10 (an early build used `asyncio.timeout`, which needs 3.11); CI now tests 3.10, 3.11 and 3.12.
* `scripts/demo_offline.py` (9-step offline demo), `scripts/version_probe.py` + `scripts/compare_versions.py` (same 18 checks on any
  checkout, side-by-side table: `docs/VERSION_COMPARISON.md`).
* Tests: 280 -> 348 (coverage 79% -> 81%).

## 2.0.0
Initial public snapshot: hybrid retrieval, LangGraph pipeline, guardrails, crosswalk v2, benchmark.
