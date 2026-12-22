import csv
import json

from legal.crosswalk import Crosswalk
from legal.review import ReviewLog
from scripts import check_reviews, review_pack


def test_review_packet_lists_unverified_entries_with_new_law_text(crosswalk, statutes, tmp_path):
    rows = review_pack.build_rows(crosswalk, statutes, limit=5)
    assert len(rows) == 5 and rows[0]["content_hash"] and rows[0]["old_provision"] != ""
    assert any(r["new_law_text_excerpt"] for r in rows)
    out = review_pack.main(["--out", str(tmp_path / "p.csv"), "--limit", "3"])
    with out.open(encoding="utf-8-sig") as f:
        assert len(list(csv.DictReader(f))) == 3


def test_packet_can_be_limited_to_modified_entries(crosswalk, statutes):
    rows = review_pack.build_rows(crosswalk, statutes, status="modified")
    assert rows and {r["status"] for r in rows} == {"modified"}


def test_a_valid_review_raises_the_entry_and_a_stale_one_is_reported(crosswalk, tmp_path):
    entry = crosswalk.entries[0]
    good = {"entry_id": entry.id, "content_hash": entry.content_hash, "decision": "confirmed", "date": "2026-12-22",
            "reviewer": {"name": "A. Advocate", "qualification": "Advocate (test)"}, "official_source": {"document": "Gazette", "page": "1"}}
    stale = {**good, "content_hash": "0000000000000000"}
    log = tmp_path / "r.jsonl"
    log.write_text("\n".join(json.dumps(x) for x in (good, stale)), encoding="utf-8")
    assert check_reviews.problems(crosswalk, ReviewLog.load(log)) == [
        f"record 2 ({entry.id}): content_hash is stale (entry changed; current is {entry.content_hash}), re-review it"]
    verified = Crosswalk.load(reviews_path=_only(tmp_path, good))
    assert verified.get(entry.id).verification_status == "human_verified"


def _only(tmp_path, record):
    p = tmp_path / "only.jsonl"
    p.write_text(json.dumps(record), encoding="utf-8")
    return p


def test_check_reviews_cli_passes_on_the_shipped_empty_log():
    assert check_reviews.main() == 0
