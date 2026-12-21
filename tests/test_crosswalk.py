import json


from legal.crosswalk import Crosswalk, content_hash
from legal.models import MAPPING_STATUSES
from legal.review import ReviewLog

SHIPPED = json.loads(open("data/mappings/crosswalk_v2.json", encoding="utf-8").read())["entries"]


def test_statuses_are_from_the_defined_taxonomy():
    assert set(MAPPING_STATUSES) >= {e["status"] for e in SHIPPED}
    assert {"direct_equivalent", "partial_equivalent", "multiple_corresponding", "consolidated", "split", "modified",
            "new_provision", "no_direct_equivalent", "not_yet_verified"} == set(MAPPING_STATUSES)


def test_nothing_ships_as_human_verified(crosswalk):
    assert all(e.verification_status != "human_verified" for e in crosswalk.entries)
    assert all(e["verification_status"] in ("unverified", "machine_checked") for e in SHIPPED)


def test_machine_checked_requires_every_check_to_pass():
    for e in SHIPPED:
        if e["verification_status"] == "machine_checked":
            assert e["machine_checks"] and all(c["passed"] for c in e["machine_checks"]), e["id"]


def test_every_entry_has_a_reason_and_references():
    for e in SHIPPED:
        assert e["reason"].strip(), e["id"]
        if e["new"]:
            assert e["references"], e["id"]


def test_old_to_new_with_subsection(crosswalk):
    e = crosswalk.to_new("IPC", "420")
    assert [n["ref"] for x in e for n in x.new] == ["318(4)"]
    assert crosswalk.to_new("ipc", "420")[0].verification_status == "machine_checked"
    assert {n["ref"] for x in crosswalk.to_new("IEA", "65B") for n in x.new} == {"63", "63(4)"}


def test_reverse_lookup_lists_all_old_provisions(crosswalk):
    old = {f"{x.old['act']} {x.old['ref']}" for x in crosswalk.to_old("BNS", "318")}
    assert {"IPC 415", "IPC 417", "IPC 418", "IPC 420"} <= old
    only4 = {x.old["ref"] for x in crosswalk.to_old("BNS", "318(4)")}
    assert "420" in only4 and "417" not in only4


def test_unknown_provision_returns_nothing_not_a_guess(crosswalk):
    assert crosswalk.to_new("IPC", "9999") == []


def test_no_direct_equivalent_and_new_provision_are_represented(crosswalk):
    z = crosswalk.to_new("IPC", "377")[0]
    assert z.status == "no_direct_equivalent" and z.new == []
    assert any(e.status == "new_provision" and e.old is None for e in crosswalk.entries)
    assert crosswalk.to_old("BSA", "61")[0].status == "new_provision"


def _one():
    e = dict(next(x for x in SHIPPED if x["id"] == "IPC-420>BNS-318(4)"))
    return e


def test_review_confirmation_must_match_hash_and_be_complete():
    e = _one()
    h = content_hash(e)
    good = {"entry_id": e["id"], "content_hash": h, "decision": "confirmed", "date": "2027-01-05",
            "reviewer": {"name": "A. Reviewer", "qualification": "Advocate, enrolment no. X"},
            "official_source": {"document": "India Code BNS PDF", "page": "112"}}
    assert Crosswalk([e], ReviewLog([good])).entries[0].verification_status == "human_verified"
    stale = {**good, "content_hash": "0" * 16}
    assert Crosswalk([e], ReviewLog([stale])).entries[0].verification_status == "machine_checked"
    anon = {**good, "reviewer": {"name": "", "qualification": ""}}
    assert Crosswalk([e], ReviewLog([anon])).entries[0].verification_status == "machine_checked"
    rejected = {**good, "decision": "rejected"}
    assert Crosswalk([e], ReviewLog([rejected])).entries[0].verification_status == "machine_checked"


def test_file_cannot_self_declare_human_verified():
    e = {**_one(), "verification_status": "human_verified"}
    assert Crosswalk([e], ReviewLog([])).entries[0].verification_status != "human_verified"


def test_editing_an_entry_voids_its_review():
    e = _one()
    review = {"entry_id": e["id"], "content_hash": content_hash(e), "decision": "confirmed", "date": "2027-01-05",
              "reviewer": {"name": "A", "qualification": "Advocate"}, "official_source": {"document": "doc"}}
    edited = {**e, "reason": "edited after review"}
    assert Crosswalk([edited], ReviewLog([review])).entries[0].verification_status != "human_verified"


def test_every_new_side_reference_resolves_in_the_corpus(statutes):
    from enhancement.section_mapper import split_ref
    for e in SHIPPED:
        if e["verification_status"] == "machine_checked":
            for n in e["new"]:
                p = statutes.find(n["act"], split_ref(n["ref"])[0])
                assert p is not None, e["id"]
                sub = split_ref(n["ref"])[1]
                assert not sub or p.subsection(sub) is not None, e["id"]
