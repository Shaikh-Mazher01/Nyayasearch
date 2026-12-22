# Verifying the data

The crosswalk (`data/mappings/crosswalk_v2.json`, 394 entries) maps IPC / CrPC / Evidence Act provisions to BNS / BNSS / BSA.
Every entry sits on a ladder, shown in the UI and the API:

| Level | Meaning | Who/what sets it |
|---|---|---|
| `unverified` | candidate only, or machine checks failed | the build scripts |
| `machine_checked` | the new-law provision exists in the ingested text and the headings look alike. **Not legal verification** | the build scripts |
| `human_verified` | a named reviewer confirmed the entry against the official text | **only** a record in `data/review/crosswalk_reviews.jsonl` |

`human_verified` can never be set from the data file: `legal/crosswalk.py` recomputes it from the review log on every load,
and a confirmation only counts while the entry's content hash is unchanged.

## Workflow for a reviewer

1. `make review-pack` writes `data/review/review_packet.csv`: one row per entry still to review, machine-checked ones first, with the
   old and new provision, the reason, failed machine checks and an excerpt of the new-law text. Use
   `python -m scripts.review_pack --status modified --limit 40` to start with the highest-risk entries.
2. Compare each row with the **official** old and new text (India Code / Gazette) and decide.
3. Append one JSON line per decision to `data/review/crosswalk_reviews.jsonl`:

   ```json
   {"entry_id": "...", "content_hash": "...", "decision": "confirmed",
    "reviewer": {"name": "A. Name", "qualification": "Advocate, Bar Council enrolment no. ..."},
    "official_source": {"document": "BNS 2023, Gazette notification ...", "page": "..."},
    "date": "2026-12-22", "notes": ""}
   ```
   `decision` is `confirmed`, `rejected` or `needs_change`. Copy `entry_id` and `content_hash` from the packet.
4. `make check-reviews` reports records that would be ignored (unknown entry, stale hash, missing reviewer/source/date).
5. Restart the API. Confirmed entries now show `HUMAN VERIFIED`; cached answers are invalidated automatically because the
   cache scope includes the crosswalk digest.

## Benchmark gold answers

`eval/benchmark/questions.py` holds 106 author-drafted questions, each with a `review` record (`pending_legal_review`). A lawyer
can mark them `reviewed_confirmed` / `reviewed_amended` there; the report states how many items are reviewed.

## OCR corrections

`data/review/ocr_corrections.jsonl` logs the 406 automatic spelling repairs made while parsing the PDFs
(`status: auto_logged_pending_review`). Spot-check them against the PDF before relying on exact wording.
