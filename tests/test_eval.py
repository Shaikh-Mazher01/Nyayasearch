from types import SimpleNamespace

from eval.build_golden import build
from eval.evaluators import citation_accuracy, has_disclaimer, retrieval_hit, zero_citation
from eval.metrics import hit_rate_at_k, mrr, ndcg_at_k, recall_at_k
from eval.monitor import summarise_runs
from eval.run_ablation import load_golden, summarise, to_markdown
from eval.variants import ALL, CORE, llm_helper_calls
from app.config import PipelineConfig


def test_metrics():
    ranked, gold = ["A", "B", "C", "D"], ["C", "Z"]
    assert recall_at_k(ranked, gold, 5) == 0.5 and hit_rate_at_k(ranked, gold, 2) == 0.0
    assert mrr(ranked, gold) == 1 / 3
    assert round(ndcg_at_k(["C", "Z"], gold, 5), 3) == 1.0 and ndcg_at_k(["A"], gold, 5) == 0.0


def test_evaluators():
    good = {"answer": "x [BNS-318]. This is general information, not legal advice.", "route": "lookup", "context_ids": ["BNS-318"], "citation_ids": ["BNS-318"]}
    bad = {"answer": "x [BNS-999]", "route": "situational", "context_ids": ["BNS-318"], "citation_ids": []}
    assert citation_accuracy(good) == 1.0 and citation_accuracy(bad) == 0.0
    assert has_disclaimer(good) == 1.0 and has_disclaimer(bad) == 0.0
    assert zero_citation(bad) == 1.0 and zero_citation(good) == 0.0
    assert retrieval_hit(good, {"gold_ids": ["BNS-318"]}) == 1.0


def test_golden_file_matches_the_handbook_shape():
    rows = load_golden()
    kinds = [r["type"] for r in rows]
    assert len(rows) == 100 and kinds.count("exact") == 40 and kinds.count("situational") == 40 and kinds.count("mapping") == 20
    assert len({r["id"] for r in rows}) == 100 and all(r["gold_ids"] for r in rows)
    assert sum(r["language"] == "hinglish" for r in rows if r["type"] == "situational") == 8
    assert rows == build()                                   # file is in sync with the parsed data + mapping table


def test_variants_are_valid_pipeline_configs():
    assert len(CORE) == 5
    for flags in ALL.values():
        PipelineConfig(**flags)                              # raises if a flag name is wrong
    assert llm_helper_calls({"use_router": False, "use_rewrite": False, "use_hyde": False}) == 0


def test_summarise_and_markdown():
    records = [
        {"type": "exact", "ranked": ["A"], "gold_ids": ["A"], "latency_ms": 10, "error": None},
        {"type": "situational", "ranked": ["X"], "gold_ids": ["A"], "latency_ms": 30, "error": None},
    ]
    s = summarise(records)
    assert s["all"]["hit@5"] == 0.5 and s["exact"]["mrr"] == 1.0
    assert "| demo |" in to_markdown({"demo": s})


def test_monitor_summary():
    runs = [
        SimpleNamespace(error=None, outputs={"route": "lookup", "cited_ids": ["BNS-318"], "flags": []}),
        SimpleNamespace(error=None, outputs={"route": "situational", "cited_ids": [], "flags": ["no_citation"]}),
        SimpleNamespace(error=None, outputs={"route": "refused", "cited_ids": [], "flags": []}),
        SimpleNamespace(error="boom", outputs=None),
    ]
    s = summarise_runs(runs)
    assert s["requests"] == 4 and s["errors"] == 1 and s["zero_citation"] == 1 and s["zero_citation_rate"] == 0.5


def test_summarise_reports_p75_ci_and_cache_hits():
    records = [{"type": "situational", "ranked": ["A"] if i < 3 else ["X"], "gold_ids": ["A"], "latency_ms": 100.0 * (i + 1),
                "error": None, "cache_hit": i == 0} for i in range(4)]
    s = summarise(records)["situational"]
    assert s["p75_ms"] == 325.0 and s["p50_ms"] == 250.0 and s["cache_hits"] == 1
    lo, hi = s["hit@5_ci95"]
    assert lo <= s["hit@5"] <= hi and s["p95_ms_uncached"] == 390.0


def test_markdown_headline_is_situational_and_flags_the_sanity_checks():
    records = [{"type": t, "ranked": ["A"], "gold_ids": ["A"], "latency_ms": 10.0, "error": None}
               for t in ("situational", "exact", "mapping")]
    table = to_markdown({"demo": summarise(records)})
    assert "situational hit@5 (95% CI)" in table and "p75" in table and "sanity checks" in table


def test_extra_variants_are_valid_and_vectorless_row_turns_dense_off():
    from eval.variants import EXTRA
    assert EXTRA["extra_vectorless_rerank_enhanced"]["use_dense"] is False
    for flags in EXTRA.values():
        PipelineConfig(**flags)
