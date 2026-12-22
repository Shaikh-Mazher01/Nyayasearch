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


# ---- infrastructure failures are not wrong answers ---------------------------------------------------------------
def test_service_outages_are_reported_separately_and_not_scored():
    from eval.benchmark.questions import ITEMS
    from eval.benchmark.run import run
    from eval.benchmark.scoring import SystemOutput
    from eval.benchmark.systems import ServiceUnavailable, System

    class Flaky(System):
        name = "flaky"

        def answer(self, question):
            if "318" in question:
                raise ServiceUnavailable("429")
            return SystemOutput("I cannot answer this.", abstained=True)

    items = ITEMS[:25]
    agg = run(Flaky(), items)["runs"][0]["aggregate"]
    failed = agg["infrastructure_failures"]["n"]
    assert failed >= 1 and agg["n_items"] == len(items) - failed


def test_nyaya_api_retries_then_gives_up(monkeypatch):
    import io
    import json
    import urllib.error

    from eval.benchmark import systems
    from eval.benchmark.systems import NyayaAPI, ServiceUnavailable

    calls = []

    class Resp(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    def fake_urlopen(req, timeout):
        calls.append(json.loads(req.data))
        if len(calls) == 1:
            raise urllib.error.HTTPError(req.full_url, 429, "rate limited", {}, None)
        if len(calls) == 2:
            return Resp(json.dumps({"answer": "unavailable", "flags": ["llm_error"], "citations": []}).encode())
        return Resp(json.dumps({"answer": "ok [BNS-318]", "flags": [], "citations": [{"short": "BNS", "section_no": "318"}]}).encode())

    monkeypatch.setattr(systems.urllib.request, "urlopen", fake_urlopen)
    monkeypatch.setattr(systems.time, "sleep", lambda s: None)
    out = NyayaAPI(backoff_s=0).answer("q")
    assert out.answer == "ok [BNS-318]" and out.citations == ["BNS-318"] and len(calls) == 3
    assert all(c["use_cache"] is False for c in calls)

    monkeypatch.setattr(systems.urllib.request, "urlopen",
                        lambda req, timeout: (_ for _ in ()).throw(urllib.error.HTTPError(req.full_url, 503, "x", {}, None)))
    with pytest.raises(ServiceUnavailable):
        NyayaAPI(retries=2, backoff_s=0).answer("q")


def test_report_recomputes_accuracy_without_outage_answers(tmp_path):
    import json

    from eval.benchmark.report import render
    a = {"correct": 1, "n_items": 2, "accuracy": .5, "accuracy_ci95_wilson": [0, 1], "mean_score": .5,
         "mean_score_ci95_bootstrap": None, "bad_claim_rate": {"rate": 0, "ci95_wilson": [0, 0]},
         "abstention": {"accuracy": 0, "n": 0}, "false_abstention_rate": {"rate": 0, "n": 0},
         "mapping_pair_precision_recall": {}, "retrieval": {}, "latency_ms": None, "cost_usd": None, "by_category": {},
         "not_measured": []}
    run = {"aggregate": a, "items": [{"id": "A", "correct": True}, {"id": "B", "correct": False}],
           "answers": {"A": {"answer": "fine"}, "B": {"answer": "The answer service is temporarily unavailable."}}}
    meta = {"system": {"name": "x"}, "date_utc": "d", "dataset": {"hash": "h", "items": 2, "review": "r"}, "repeats": 1, "command": "c"}
    f = tmp_path / "r.json"
    f.write_text(json.dumps({"meta": meta, "runs": [run]}), encoding="utf-8")
    assert "Excluding them: **1/1 = 100.0%**" in render([f])
