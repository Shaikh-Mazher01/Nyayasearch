"""Export a review packet for a legal reviewer (a lawyer or law student), one row per crosswalk entry that is not yet
human-verified. The reviewer compares old and new wording with the OFFICIAL text, then records a decision in
data/review/crosswalk_reviews.jsonl (format: legal/review.py, steps: docs/DATA_VERIFICATION.md).

    python -m scripts.review_pack                       # -> data/review/review_packet.csv, machine-checked entries first
    python -m scripts.review_pack --status modified     # only entries whose wording changed (highest legal risk)
    python -m scripts.review_pack --limit 40 --out /tmp/batch1.csv

This script only PREPARES material. It never writes a sign-off: a verification must come from a named human."""
import argparse
import csv
from pathlib import Path

from legal.crosswalk import Crosswalk
from legal.statutes import StatuteStore

RANK = {"machine_checked": 0, "unverified": 1}
COLUMNS = ["entry_id", "content_hash", "old_provision", "new_provisions", "status", "verification_status", "reason",
           "failed_machine_checks", "new_law_headings", "new_law_text_excerpt", "decision (confirmed/rejected/needs_change)",
           "official_source (document + page)", "reviewer_notes"]


def build_rows(crosswalk: Crosswalk, statutes: StatuteStore, status: str | None = None, limit: int | None = None) -> list[dict]:
    todo = [e for e in crosswalk.entries if e.verification_status != "human_verified" and (not status or e.status == status)]
    todo.sort(key=lambda e: (RANK.get(e.verification_status, 2), e.id))
    rows = []
    for e in todo[:limit]:
        provs = [statutes.find(n["act"], n["ref"].split("(")[0]) for n in e.new]
        rows.append({
            "entry_id": e.id, "content_hash": e.content_hash,
            "old_provision": f"{e.old['act']} {e.old['ref']}" if e.old else "(none)",
            "new_provisions": ", ".join(f"{n['act']} {n['ref']}" for n in e.new) or "(none)",
            "status": e.status, "verification_status": e.verification_status, "reason": e.reason,
            "failed_machine_checks": "; ".join(c["check"] for c in e.machine_checks if not c["passed"]),
            "new_law_headings": " | ".join(p.heading for p in provs if p),
            "new_law_text_excerpt": " | ".join(p.text_retrieval[:500] for p in provs if p),
        })
    return rows


def main(argv=None) -> Path:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, default=Path("data/review/review_packet.csv"))
    ap.add_argument("--status", help="only entries with this crosswalk status, e.g. modified")
    ap.add_argument("--limit", type=int)
    args = ap.parse_args(argv)
    rows = build_rows(Crosswalk.load(), StatuteStore.load(), args.status, args.limit)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("w", encoding="utf-8-sig", newline="") as f:          # utf-8-sig: opens correctly in Excel
        w = csv.DictWriter(f, fieldnames=COLUMNS, restval="")
        w.writeheader()
        w.writerows(rows)
    print(f"{len(rows)} entries -> {args.out}")
    return args.out


if __name__ == "__main__":
    main()
