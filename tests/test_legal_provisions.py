import json
from pathlib import Path


from legal.ocr import build_vocab, repair_text, _lower_counts
from legal.statutes import parse_as_on
from legal.subsections import parse_subsections

ROOT = Path(__file__).resolve().parent.parent


def test_subsections_split_in_sequence_and_keep_every_character():
    text = "10. Test.\u2014(1) First rule applies. (2) Second rule: (a) one; (b) two; (c) three. (3) Third, see sub-section (2) of section 5."
    pre, subs = parse_subsections(text)
    assert [s.label for s in subs] == ["(1)", "(2)", "(3)"]
    assert [c.label for c in subs[1].clauses] == ["(a)", "(b)", "(c)"]
    assert "sub-section (2) of section 5" in subs[2].text          # cross-reference is not a new subsection
    joined = " ".join(s.text for s in subs)
    assert "First rule applies" in joined and "three." in joined


def test_unsplittable_text_stays_whole():
    pre, subs = parse_subsections("5. Heading.\u2014Plain sentence without markers.")
    assert subs == [] and "Plain sentence" in pre


def test_real_bns_318_has_four_subsections_with_the_punishment_in_the_fourth(statutes):
    p = statutes.get("BNS-318")
    assert [s.label for s in p.subsections][:4] == ["(1)", "(2)", "(3)", "(4)"]
    assert "seven years" in p.subsection("(4)").text


def test_original_text_is_never_modified_by_cleaning(statutes):
    rows = {json.loads(l)["id"]: json.loads(l)["text"]
            for l in (ROOT / "data/processed/sections.jsonl").read_text(encoding="utf-8").splitlines()}
    assert len(statutes) == len(rows)
    assert all(p.text_original == rows[p.id] for p in statutes.all())


def test_every_logged_repair_is_traceable(statutes):
    n = 0
    for p in statutes.all():
        for r in p.ocr_repairs:
            n += 1
            assert r["from"] in p.text_original and r["to"] in p.text_retrieval and r["status"] == "auto_logged_pending_review"
        if not p.ocr_repairs:
            assert p.text_retrieval == p.text_original
    assert n > 300


def test_repair_needs_a_unique_frequent_neighbour():
    low = _lower_counts(build_vocab(["within " * 10 + "wrongfully " * 10 + "weithin"]))
    fixed, repairs, _ = repair_text("weithin the court", low)
    assert fixed.startswith("within") and repairs[0]["rule"] == "single_letter_insertion"
    fixed, repairs, _ = repair_text("zzqqx the court", low)
    assert repairs == [] and fixed.startswith("zzqqx")


def test_as_on_parsing_never_guesses():
    assert parse_as_on("6th October, 2025") == "2025-10-06"
    assert parse_as_on("6th October, 2C025") == ""
    assert parse_as_on("") == ""


def test_known_data_defects_are_flagged_not_hidden(statutes):
    assert statutes.get("BSA-1").as_on == "" and statutes.get("BSA-1").as_on_raw
    assert statutes.get("MTA-11").act_kind == "model_law"
    assert all(p.verification_status == "unverified" for p in statutes.all())      # no human has compared any text yet


def test_digest_changes_when_text_changes(statutes):
    from legal.statutes import StatuteStore
    a = statutes.digest()
    p = statutes.get("BNS-318").model_copy(update={"text_retrieval": "changed"})
    assert StatuteStore([p]).digest() != StatuteStore([statutes.get("BNS-318")]).digest() and a
