"""Ablation study: how much does each component add, and what does it cost in latency?

    python -m eval.run_ablation                # the 5 core rows (dense, BM25, hybrid, +rerank, +enhancement)
    python -m eval.run_ablation --all          # + leave-one-out rows for every single technique
    python -m eval.run_ablation --with-answers # also generate answers (uses many more Groq calls)
    python -m eval.run_ablation --only extra_vectorless_rerank_enhanced   # no dense search at all
    python -m eval.run_ablation --cache-mode llm   # reuse cached LLM calls (fast reruns; latency is then NOT cold)

Retrieval-only by default (generate_answer=False): it measures the search stack without paying for answers.
Writes a markdown table to eval/results/.
"""
import argparse
import asyncio
import json
import os
import time
from collections import defaultdict
from pathlib import Path

os.environ.setdefault("LANGSMITH_PROJECT", "nyayasearch-eval")   # keep eval traces out of the dev/prod project (set before .env loads)

from eval.metrics import hit_rate_at_k, mrr, ndcg_at_k, percentile, recall_at_k, wilson_interval
from eval.variants import ALL, CORE, llm_helper_calls

GOLDEN = Path(__file__).parent / "golden_questions.jsonl"
K = 5


def load_golden(path: Path = GOLDEN) -> list[dict]:
    return [json.loads(l) for l in path.read_text(encoding="utf-8").splitlines() if l.strip()]


async def run_variant(pipeline, rows: list[dict], overrides: dict, concurrency: int = 2) -> list[dict]:
    """Run every golden question with the given config flags. Returns one record per question."""
    gate = asyncio.Semaphore(concurrency)        # be gentle with Groq / Pinecone rate limits

    async def one(row: dict) -> dict:
        async with gate:
            started = time.perf_counter()
            try:
                r = await pipeline.ask(row["question"], debug=True, config_overrides=overrides)
                ranked = (r.debug or {}).get("context_ids") or [c["id"] for c in r.citations]
                route, error = r.route, None
                cache_hit = any(f.startswith("cache_hit") for f in r.flags)
            except Exception as exc:                 # a failed question counts as a miss, the run continues
                ranked, route, error, cache_hit = [], "error", str(exc)[:120], False
            return {**row, "ranked": ranked, "route": route, "error": error, "cache_hit": cache_hit,
                    "latency_ms": (time.perf_counter() - started) * 1000}

    return await asyncio.gather(*(one(r) for r in rows))


def summarise(records: list[dict]) -> dict:
    """Metrics per question type and overall. Latency has p50/p75/p95; hit@k has a Wilson 95% interval."""
    groups: dict[str, list[dict]] = defaultdict(list)
    for r in records:
        groups[r["type"]].append(r)
        groups["all"].append(r)
    out = {}
    for name, rs in groups.items():
        hits = [hit_rate_at_k(r["ranked"], r["gold_ids"], K) for r in rs]
        lat = [r["latency_ms"] for r in rs]
        cold = [r["latency_ms"] for r in rs if not r.get("cache_hit")]
        out[name] = {
            "n": len(rs),
            f"hit@{K}": sum(hits) / len(rs),
            f"hit@{K}_ci95": list(wilson_interval(int(sum(hits)), len(hits))),
            f"recall@{K}": sum(recall_at_k(r["ranked"], r["gold_ids"], K) for r in rs) / len(rs),
            "mrr": sum(mrr(r["ranked"], r["gold_ids"]) for r in rs) / len(rs),
            f"ndcg@{K}": sum(ndcg_at_k(r["ranked"], r["gold_ids"], K) for r in rs) / len(rs),
            "p50_ms": percentile(lat, 0.50),
            "p75_ms": percentile(lat, 0.75),
            "p95_ms": percentile(lat, 0.95),
            "cache_hits": sum(1 for r in rs if r.get("cache_hit")),
            "p95_ms_uncached": percentile(cold, 0.95),
            "errors": sum(1 for r in rs if r["error"]),
        }
    return out


def to_markdown(results: dict[str, dict]) -> str:
    """Headline = situational questions (the only ones that really test retrieval).
    Exact and mapping are lookup sanity checks: the question names the section, so ~1.00 is expected."""
    lines = [
        f"| variant | situational hit@{K} (95% CI) | sit. MRR | sit. nDCG@{K} | sit. p50 ms | sit. p75 ms | sit. p95 ms "
        f"| exact hit@{K}* | mapping hit@{K}* | LLM helper calls |",
        "|---|---|---|---|---|---|---|---|---|---|",
    ]
    for name, summary in results.items():
        sit = summary.get("situational")
        g = lambda t, m, summary=summary: f"{summary[t][m]:.2f}" if t in summary else "-"
        if sit:
            lo, hi = sit.get(f"hit@{K}_ci95", [0, 0])
            hit = f"{sit[f'hit@{K}']:.2f} [{lo:.2f}-{hi:.2f}]"
            cells = [hit, f"{sit['mrr']:.2f}", f"{sit[f'ndcg@{K}']:.2f}", sit["p50_ms"], sit.get("p75_ms", "-"), sit["p95_ms"]]
        else:
            cells = ["-"] * 6
        lines.append("| " + " | ".join([name, *map(str, cells), g("exact", f"hit@{K}"), g("mapping", f"hit@{K}"),
                                         str(llm_helper_calls(ALL.get(name, {})))]) + " |")
    lines.append("")
    lines.append("\\* lookup sanity checks: the question names the section (exact) or the mapping table feeds both the "
                 "mapper and the answer key (mapping), so these are expected to be ~1.00 and say little about retrieval.")
    return "\n".join(lines)


async def main() -> None:
    from app.config import get_settings
    from app.deps import build_services

    ap = argparse.ArgumentParser()
    ap.add_argument("--all", action="store_true", help="also run the leave-one-out variants")
    ap.add_argument("--with-answers", action="store_true", help="generate answers too (costly)")
    ap.add_argument("--concurrency", type=int, default=2)
    ap.add_argument("--only", nargs="*", help="run only these variant names")
    ap.add_argument("--cache-mode", choices=["off", "llm", "full"], default="off",
                    help="off (default) = honest cold latency; llm = reuse cached LLM/re-rank calls from earlier runs")
    args = ap.parse_args()

    services = build_services(get_settings())
    services.pipeline.allow_overrides = True
    if services.cache:
        services.cache.set_mode(args.cache_mode)
    print(f"cache mode: {args.cache_mode}", flush=True)
    rows = load_golden()
    variants = {k: v for k, v in (ALL if args.all else CORE).items() if not args.only or k in args.only}

    results = {}
    for name, flags in variants.items():
        flags = {**flags, "generate_answer": args.with_answers}
        print(f"running {name} ...", flush=True)
        results[name] = summarise(await run_variant(services.pipeline, rows, flags, args.concurrency))

    table = to_markdown(results)
    out_dir = Path(__file__).parent / "results"
    out_dir.mkdir(exist_ok=True)
    stamp = time.strftime("%Y%m%d-%H%M%S")
    (out_dir / f"ablation_{stamp}.md").write_text(table + "\n", encoding="utf-8")
    meta = {"cache_mode": args.cache_mode, "with_answers": args.with_answers, "concurrency": args.concurrency}
    (out_dir / f"ablation_{stamp}.json").write_text(json.dumps({"meta": meta, **results}, indent=1), encoding="utf-8")
    print("\n" + table)


if __name__ == "__main__":
    asyncio.run(main())
