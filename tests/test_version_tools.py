import json
from pathlib import Path

from scripts import compare_versions, demo_offline, version_probe


def test_every_probe_passes_on_the_current_code():
    """The 18 probes encode the bugs fixed in v2.1 (and controls that must keep working). A failure = a bug came back."""
    failed = [(p["id"], p["actual"]) for p in version_probe.RESULTS if not p["passed"]]
    assert len(version_probe.RESULTS) == 18 and not failed, failed


def test_probe_writes_a_json_file(tmp_path):
    out = tmp_path / "p.json"
    version_probe.main(["--label", "t", "--out", str(out)])
    body = json.loads(out.read_text(encoding="utf-8"))
    assert body["label"] == "t" and len(body["probes"]) == 18


def test_stored_v20_vs_v21_results_are_consistent():
    old = json.loads(Path("docs/version_results/v2.0.json").read_text(encoding="utf-8"))
    new = json.loads(Path("docs/version_results/v2.1.json").read_text(encoding="utf-8"))
    assert sum(p["passed"] for p in old["probes"]) == 5 and all(p["passed"] for p in new["probes"])


def test_compare_table_has_a_row_per_probe_and_the_benchmark(tmp_path):
    text = compare_versions.main(["docs/version_results/v2.0.json", "docs/version_results/v2.1.json", "--bench",
                                  "eval/benchmark/results/nyayasearch-full-pipeline-20261221T162708Z.json",
                                  "--out", str(tmp_path / "c.md")])
    assert text.count("| P") == 3 and "51/96 = 53.1%" in text and "5/18" in text


def test_demo_step9_shows_the_guard_replacing_a_bad_answer(capsys):
    demo_offline.main(["--only", "9"])
    out = capsys.readouterr().out
    assert "abstained_unsupported" in out and "claim_check_limited_language" in out and "mapping_unverified" in out
