"""Cold/warm timings of the LOCAL components only. LLM (Groq), dense retrieval and cross-encoder are NOT measured here
(offline, without network access or API keys); the 22.87 s median from the v1.3 README is therefore not re-measured here.
python -m scripts.bench_local [--out docs/PERFORMANCE_LOCAL.json]"""
import argparse
import json
import platform
import statistics
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def timed(fn, n=1):
    xs = []
    for _ in range(n):
        t = time.perf_counter()
        fn()
        xs.append((time.perf_counter() - t) * 1000)
    return xs


def stat(xs):
    xs = sorted(xs)
    return {"n": len(xs), "median_ms": round(statistics.median(xs), 3), "p95_ms": round(xs[min(len(xs) - 1, int(0.95 * len(xs)))], 3)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(ROOT / "docs/PERFORMANCE_LOCAL.json"))
    a = ap.parse_args()
    from enhancement.router import rule_route
    from legal.claims import validate_answer  # noqa: F401
    from legal.compare import compare_texts
    from legal.crosswalk import Crosswalk
    from legal.statutes import StatuteStore
    from legal.subsections import parse_subsections
    from retrieval.bm25 import BM25Index, bm25_search
    from retrieval.docstore import DocStore
    from retrieval.filters import SearchFilters
    res = {"env": {"python": platform.python_version(), "machine": platform.machine(), "cpu_count": __import__("os").cpu_count()}, "cold": {}, "warm": {}}
    holder = {}
    res["cold"]["docstore_load"] = stat(timed(lambda: holder.__setitem__("ds", DocStore.load(ROOT / "data/processed/sections.jsonl"))))
    res["cold"]["bm25_build"] = stat(timed(lambda: holder.__setitem__("bm", BM25Index(holder["ds"].all()))))
    res["cold"]["statute_store_load"] = stat(timed(lambda: holder.__setitem__("st", StatuteStore.load())))
    res["cold"]["crosswalk_load"] = stat(timed(lambda: holder.__setitem__("cw", Crosswalk.load())))
    qs = ["cheating by personation using computer resource", "punishment for theft", "electronic record admissibility", "bail non-bailable offence", "consumer complaint limitation"]
    bm, st, cw = holder["bm"], holder["st"], holder["cw"]
    res["warm"]["bm25_search_top10_per_5_queries"] = stat(timed(lambda: [bm25_search(bm, q, 10, SearchFilters()) for q in qs], 40))
    res["warm"]["rule_route"] = stat(timed(lambda: [rule_route(q, []) for q in qs], 200))
    p = st.find("BNS", "318")
    res["warm"]["parse_subsections_bns318"] = stat(timed(lambda: parse_subsections(p.text_retrieval), 200))
    res["warm"]["crosswalk_lookup"] = stat(timed(lambda: cw.to_new("IPC", "420"), 500))
    res["warm"]["compare_texts_bns318_vs_self"] = stat(timed(lambda: compare_texts(p.text_retrieval, p.text_retrieval), 50))
    res["not_measured"] = ["Groq LLM latency", "Pinecone / local dense retrieval", "cross-encoder rerank", "end-to-end /ask p50/p95", "concurrency under load"]
    Path(a.out).write_text(json.dumps(res, indent=1))
    print(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
