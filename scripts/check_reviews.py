"""Validate data/review/crosswalk_reviews.jsonl before committing it: every record must point at a real entry, carry the
entry's CURRENT content hash, and name a reviewer, qualification, official source and date.

    python -m scripts.check_reviews            # exit code 1 if any record would be ignored by the loader

Records that fail these checks are silently ignored by legal/review.py (they never raise an entry to human_verified),
so run this to find out why a confirmation does not show up."""
import sys
from pathlib import Path

from legal.crosswalk import Crosswalk
from legal.review import ReviewLog

DECISIONS = {"confirmed", "rejected", "needs_change"}


def problems(crosswalk: Crosswalk, log: ReviewLog) -> list[str]:
    out = []
    for n, r in enumerate(log.records, 1):
        where = f"record {n} ({r.get('entry_id', '?')})"
        entry = crosswalk.get(r.get("entry_id", ""))
        if entry is None:
            out.append(f"{where}: no such crosswalk entry")
            continue
        if r.get("decision") not in DECISIONS:
            out.append(f"{where}: decision must be one of {sorted(DECISIONS)}")
        if r.get("content_hash") != entry.content_hash:
            out.append(f"{where}: content_hash is stale (entry changed; current is {entry.content_hash}), re-review it")
        if not ReviewLog.valid(r):
            out.append(f"{where}: reviewer name, qualification, official_source.document and date are all required")
    return out


def main(path: Path | None = None) -> int:
    path = path or Path("data/review/crosswalk_reviews.jsonl")
    cw = Crosswalk.load(reviews_path=Path("/nonexistent"))          # entry hashes do not depend on the review log
    found = problems(cw, ReviewLog.load(path))
    for line in found:
        print("PROBLEM:", line)
    print(f"{len(ReviewLog.load(path).records)} review records checked, {len(found)} problems")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
