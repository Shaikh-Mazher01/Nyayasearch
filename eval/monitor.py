"""Pull recent production traces from LangSmith and print the numbers worth watching.
Exit code 1 when the zero-citation rate is too high, so cron / a CI job can raise the alarm.

    python -m eval.monitor --hours 24 --max-zero-citation-rate 0.05

(LangSmith can also alert on this directly: see docs/LANGSMITH.md.)"""
import argparse
import sys
from collections import Counter
from datetime import datetime, timedelta, timezone


def summarise_runs(runs: list) -> dict:
    """`runs` = root runs of nyayasearch_ask. Works on any objects with .outputs, .error, .tags."""
    total, errors, zero, per_route, flags = 0, 0, 0, Counter(), Counter()
    for run in runs:
        total += 1
        if getattr(run, "error", None):
            errors += 1
            continue
        out = run.outputs or {}
        route = out.get("route", "unknown")
        per_route[route] += 1
        flags.update(f for f in (out.get("flags") or []))
        if route != "refused" and not out.get("cited_ids"):
            zero += 1
    answered = total - errors - per_route.get("refused", 0)
    return {"requests": total, "errors": errors, "by_route": dict(per_route), "flags": dict(flags),
            "zero_citation": zero, "zero_citation_rate": round(zero / answered, 4) if answered else 0.0}


def main() -> None:
    from langsmith import Client

    from app.config import get_settings

    ap = argparse.ArgumentParser()
    ap.add_argument("--hours", type=int, default=24)
    ap.add_argument("--max-zero-citation-rate", type=float, default=0.05)
    args = ap.parse_args()

    client = Client()
    since = datetime.now(timezone.utc) - timedelta(hours=args.hours)
    runs = list(client.list_runs(project_name=get_settings().langsmith_project, is_root=True, start_time=since,
                                 filter='eq(name, "nyayasearch_ask")'))
    summary = summarise_runs(runs)
    print(summary)
    if summary["zero_citation_rate"] > args.max_zero_citation_rate:
        print(f"ALERT: zero-citation rate {summary['zero_citation_rate']:.1%} is above {args.max_zero_citation_rate:.0%}")
        sys.exit(1)


if __name__ == "__main__":
    main()
