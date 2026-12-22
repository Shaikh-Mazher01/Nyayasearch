"""python -m eval.benchmark.run --system deterministic [--repeats N] [--out DIR]
python -m eval.benchmark.run --system nyaya-api --base-url http://localhost:8000 --pause 2   (needs ALLOW_CONFIG_OVERRIDES=true)

Writes results/<system>-<UTC time>.json containing dataset hash, system info, per-item scores and aggregates with 95% CIs.
Reports are produced from these files only (report.py)."""
import argparse
import hashlib
import json
import os
import platform
import statistics
import sys
import time
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

from eval.benchmark.questions import ITEMS
from eval.benchmark.scoring import mapping_precision_recall, retrieval_metrics, score
from eval.benchmark.systems import BM25Only, Deterministic, NyayaAPI, OpenAICompat, Replay, ServiceUnavailable
from observability.stats import bootstrap_ci, wilson_interval

RESULTS = Path(__file__).resolve().parent / "results"
CODE_VERSION = "2.1.0"


def _pct(values, p):
    xs = sorted(values)
    pos = p * (len(xs) - 1)
    lo = int(pos)
    hi = min(lo + 1, len(xs) - 1)
    return xs[lo] + (xs[hi] - xs[lo]) * (pos - lo)


def dataset_hash() -> str:
    return hashlib.sha256(json.dumps([i.model_dump(mode="json") for i in ITEMS], sort_keys=True).encode()).hexdigest()[:16]


def aggregate(scored: list[dict], outputs: dict, items, infra_failures: list[dict] | None = None) -> dict:
    n = len(scored)
    ok = sum(s["correct"] for s in scored)
    lo, hi = wilson_interval(ok, n)
    by_cat = defaultdict(list)
    for s in scored:
        by_cat[s["category"]].append(s)
    comp = defaultdict(list)
    for s in scored:
        for k, v in s["components"].items():
            comp[k].append(v)
    abst_items = [s for s in scored if s["expected_behaviour"] in ("abstain", "clarify")]
    ans_items = [s for s in scored if s["expected_behaviour"] == "answer"]
    lat = [s["latency_ms"] for s in scored if s["latency_ms"] is not None]
    costs = [s["cost_usd"] for s in scored if s["cost_usd"] is not None]
    ci = lambda vals: [round(x, 3) for x in bootstrap_ci(vals)] if len(vals) > 1 else None
    return {
        "infrastructure_failures": {"n": len(infra_failures or []), "items": infra_failures or [],
                                    "note": "not scored: the system was unavailable, which says nothing about answer quality"},
        "n_items": n, "correct": ok, "accuracy": round(ok / n, 4), "accuracy_ci95_wilson": [round(lo, 4), round(hi, 4)],
        "mean_score": round(statistics.mean(s["score"] for s in scored), 4), "mean_score_ci95_bootstrap": ci([s["score"] for s in scored]),
        "by_category": {c: {"n": len(v), "correct": sum(x["correct"] for x in v), "mean_score": round(statistics.mean(x["score"] for x in v), 3),
                            "accuracy_ci95_wilson": [round(t, 3) for t in wilson_interval(sum(x["correct"] for x in v), len(v))]} for c, v in sorted(by_cat.items())},
        "components_mean": {k: {"n": len(v), "mean": round(statistics.mean(v), 3), "ci95": ci(v)} for k, v in sorted(comp.items())},
        "abstention": {"n": len(abst_items), "accuracy": round(statistics.mean(x["components"]["abstention"] for x in abst_items), 3) if abst_items else None},
        "false_abstention_rate": {"n": len(ans_items), "rate": round(sum(x["false_abstention"] or x["abstained"] for x in ans_items) / len(ans_items), 3) if ans_items else None},
        "bad_claim_rate": {"n": n, "rate": round(sum(bool(s["bad_claims"]) for s in scored) / n, 4),
                           "ci95_wilson": [round(t, 4) for t in wilson_interval(sum(bool(s["bad_claims"]) for s in scored), n)]},
        "mapping_pair_precision_recall": mapping_precision_recall(items, outputs),
        "retrieval": retrieval_metrics(items, outputs),
        "latency_ms": {"median": round(_pct(lat, 0.5), 3), "p95": round(_pct(lat, 0.95), 3)} if lat else None,
        "cost_usd": {"per_question": round(statistics.mean(costs), 6), "total": round(sum(costs), 4)} if costs else None,
        "not_measured": ["faithfulness (needs LLM judge or human)", "answer completeness beyond key-fact coverage (needs human)",
                         "claim support rate (only systems that expose claims; see legal/claims.py tests)"],
    }


def build_system(args):
    if args.system == "deterministic":
        return Deterministic()
    if args.system == "bm25":
        return BM25Only()
    if args.system == "openai":
        return OpenAICompat(args.model, args.base_url, args.key_env, args.price_in, args.price_out, args.temperature)
    if args.system == "nyaya-api":
        return NyayaAPI(args.base_url, os.environ.get(args.nyaya_key_env, ""), args.retries, pause_s=args.pause)
    if args.system == "replay":
        return Replay(args.model, Path(args.replay_file))
    raise SystemExit(f"unknown system {args.system}")


def run(system, items, repeats: int = 1) -> dict:
    all_runs = []
    for rep in range(repeats):
        outputs, scored, failed = {}, [], []
        for it in items:
            try:
                out = system.answer_for(it.id) if hasattr(system, "answer_for") else system.answer(it.question)
            except ServiceUnavailable as exc:
                failed.append({"id": it.id, "category": it.category, "error": str(exc)})
                continue
            outputs[it.id] = out
            scored.append(score(it, out))
        answered = [it for it in items if it.id in outputs]
        all_runs.append({"repeat": rep + 1, "aggregate": aggregate(scored, outputs, answered, failed), "items": scored,
                         "answers": {k: {"answer": v.answer, "citations": v.citations} for k, v in outputs.items()}})
    return {"runs": all_runs}


def main(argv=None) -> Path:
    ap = argparse.ArgumentParser()
    ap.add_argument("--system", default="deterministic", choices=["deterministic", "bm25", "openai", "nyaya-api", "replay"])
    ap.add_argument("--model", default=""), ap.add_argument("--base-url", default="https://api.openai.com/v1")
    ap.add_argument("--key-env", default="OPENAI_API_KEY"), ap.add_argument("--price-in", type=float, default=0.0)
    ap.add_argument("--price-out", type=float, default=0.0), ap.add_argument("--temperature", type=float, default=0.0)
    ap.add_argument("--replay-file", default=""), ap.add_argument("--repeats", type=int, default=1)
    ap.add_argument("--nyaya-key-env", default="NYAYA_API_KEY", help="env var holding the X-API-Key for --system nyaya-api")
    ap.add_argument("--retries", type=int, default=4, help="nyaya-api: retries per question on 429/5xx/llm_error")
    ap.add_argument("--pause", type=float, default=0.0, help="nyaya-api: seconds to wait after each question (rate limits)")
    ap.add_argument("--out", default=str(RESULTS))
    args = ap.parse_args(argv)
    system = build_system(args)
    t0 = time.time()
    body = run(system, ITEMS, args.repeats)
    meta = {"date_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"), "system": system.info() if hasattr(system, "info") else {},
            "dataset": {"items": len(ITEMS), "hash": dataset_hash(), "review": "all items pending_legal_review"},
            "code_version": CODE_VERSION, "python": platform.python_version(), "repeats": args.repeats,
            "wall_seconds": round(time.time() - t0, 2), "command": "python -m eval.benchmark.run " + " ".join(argv or sys.argv[1:])}
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    safe = "".join(c if c.isalnum() or c in "-_." else "_" for c in system.name)
    path = out_dir / f"{safe}-{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')}.json"
    path.write_text(json.dumps({"meta": meta, **body}, indent=1, ensure_ascii=False), encoding="utf-8")
    a = body["runs"][0]["aggregate"]
    skipped = a["infrastructure_failures"]["n"]
    print(f"{system.name}: accuracy {a['accuracy']} CI95 {a['accuracy_ci95_wilson']} mean_score {a['mean_score']} "
          f"(scored {a['n_items']}, infrastructure failures {skipped}) -> {path}")
    return path


if __name__ == "__main__":
    main()
