import pytest

from eval.benchmark.questions import ITEMS
from eval.benchmark.refs import extract_refs, parse_ref
from eval.benchmark.run import run
from eval.benchmark.scoring import SystemOutput, score
from eval.benchmark.systems import BM25Only, Deterministic


def test_refs_both_orders_and_subsections():
    r = extract_refs("Compare IPC 415 with section 318(4) of the Bharatiya Nyaya Sanhita and BSA s. 63(4)(c)")
    assert ("IPC", "415", "") in r and ("BNS", "318", "(4)") in r and ("BSA", "63", "(4)(c)") in r


def test_parse_ref():
    assert parse_ref("BNS-318(4)") == ("BNS", "318", "(4)")


def test_dataset_integrity():
    ids = [i.id for i in ITEMS]
    assert len(ids) == len(set(ids)) >= 100
    assert all(i.review.status == "pending_legal_review" for i in ITEMS)


def test_scorer_not_vacuous():
    it = next(i for i in ITEMS if i.expected_behaviour == "answer")
    empty = score(it, SystemOutput("I do not know."))
    assert not empty["correct"] and empty["score"] < 0.5


def test_scorer_rewards_abstention_only_when_expected():
    un = next(i for i in ITEMS if i.expected_behaviour == "abstain")
    ok = next(i for i in ITEMS if i.expected_behaviour == "answer")
    assert score(un, SystemOutput("Cannot answer.", abstained=True))["components"]["abstention"] == 1.0
    assert score(ok, SystemOutput("Cannot answer.", abstained=True))["correct"] is False


@pytest.fixture(scope="module")
def det():
    return Deterministic()


def test_deterministic_system_behaviours(det):
    a = det.answer("What is IPC 420 in the new law?")
    assert not a.abstained and a.mapping and "not legal advice" in a.answer.lower()
    assert det.answer("Will I win my cheating case?").abstained
    assert det.answer("What does section 420 say?").abstained is False  # asks which Act
    assert det.answer("What does BNS section 9999 say?").abstained


def test_runner_aggregate_shape(det):
    subset = ITEMS[:12]
    body = run(det, subset)
    agg = body["runs"][0]["aggregate"]
    assert agg["n_items"] == 12 and 0 <= agg["accuracy"] <= 1 and "not_measured" in agg


def test_bm25_baseline_runs():
    out = BM25Only().answer("cheating by personation using computer resource")
    assert out.retrieved and out.cost_usd == 0.0


def test_blind_packet_hides_identity(tmp_path):
    import json

    from eval.benchmark.compare_ai import blind_packet, unblind
    f1, f2 = tmp_path / "sysA.jsonl", tmp_path / "sysB.jsonl"
    f1.write_text(json.dumps({"id": "NB-001", "answer": "x"}))
    f2.write_text(json.dumps({"id": "NB-001", "answer": "y"}))
    blind_packet([f1, f2], tmp_path / "o")
    packet = (tmp_path / "o/packet.jsonl").read_text()
    assert "sysA" not in packet and "sysB" not in packet
    key = json.loads((tmp_path / "o/key.json").read_text())
    sc = tmp_path / "s.jsonl"
    sc.write_text("\n".join(json.dumps({"blind_id": b, "score": 1.0}) for b in key))
    assert set(unblind(sc, tmp_path / "o/key.json")) == {"sysA", "sysB"}
