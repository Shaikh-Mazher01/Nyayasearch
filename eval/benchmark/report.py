"""python -m eval.benchmark.report results/<file>.json [more.json ...] [--out REPORT.md]
Every number comes from the results files. Nothing is typed in by hand. Output is always UTF-8
(PowerShell's `>` redirect writes UTF-16: use --out instead)."""
import argparse
import json
from pathlib import Path

UNAVAILABLE = "temporarily unavailable"


def _unavailable_ids(run: dict) -> list[str]:
    """Items whose answer is the API's 'service unavailable' text: older result files scored these as wrong answers."""
    return [i for i, a in run.get("answers", {}).items() if UNAVAILABLE in a.get("answer", "")]


def render(paths: list[Path]) -> str:
    out = ["# NyayaSearch benchmark report (generated)", "",
           "> Gold answers are author-drafted and **pending legal review**. Scores are deterministic regex/reference checks, "
           "not expert grading. Faithfulness and completeness are not measured. Treat as an engineering regression signal, "
           "not a legal accuracy claim.", "",
           "> The `nyayasearch-deterministic` system is a rule-based reference whose patterns were written against this "
           "benchmark's phrasing: read it as an upper bound for rules, not as a fair competitor to the LLM pipeline.", ""]
    for p in paths:
        d = json.loads(Path(p).read_text(encoding="utf-8"))
        m, run = d["meta"], d["runs"][0]
        a = run["aggregate"]
        out += [f"## {m['system'].get('name', '?')} ({Path(p).name})", "",
                f"- Date (UTC): {m['date_utc']}; dataset `{m['dataset']['hash']}` ({m['dataset']['items']} items, {m['dataset']['review']}); repeats: {m['repeats']}",
                f"- Command: `{m['command']}`",
                f"- Accuracy (score>=0.8 and no bad claim): **{a['correct']}/{a['n_items']} = {a['accuracy']:.1%}**, Wilson 95% CI {a['accuracy_ci95_wilson']}"]
        infra = a.get("infrastructure_failures", {}).get("n", 0)
        if infra:
            out.append(f"- Infrastructure failures (not scored): **{infra}** items")
        down = _unavailable_ids(run)
        if down:                                            # result files from before the runner separated outages
            kept = [i for i in run["items"] if i["id"] not in set(down)]
            ok = sum(i["correct"] for i in kept)
            out.append(f"- **{len(down)} answers are the API's \"service unavailable\" text (an outage or rate limit, not a "
                       f"wrong answer).** Excluding them: **{ok}/{len(kept)} = {ok / len(kept):.1%}**")
        out += [f"- Mean score {a['mean_score']} (bootstrap 95% CI {a['mean_score_ci95_bootstrap']})",
                f"- Bad-claim rate {a['bad_claim_rate']['rate']:.1%} (CI {a['bad_claim_rate']['ci95_wilson']})",
                f"- Abstention accuracy on abstain/clarify items: {a['abstention']['accuracy']} (n={a['abstention']['n']}); false-abstention rate on answerable items: {a['false_abstention_rate']['rate']} (n={a['false_abstention_rate']['n']})",
                f"- Mapping pairs: {a['mapping_pair_precision_recall']}", f"- Retrieval: {a['retrieval']}",
                f"- Latency ms: {a['latency_ms']}; cost: {a['cost_usd']}", "",
                "| Category | n | correct | mean score | Wilson 95% CI |", "|---|---|---|---|---|"]
        for c, v in a["by_category"].items():
            out.append(f"| {c} | {v['n']} | {v['correct']} | {v['mean_score']} | {v['accuracy_ci95_wilson']} |")
        out += ["", "Not measured: " + "; ".join(a["not_measured"]), ""]
    return "\n".join(out)


def main(argv=None) -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("files", nargs="+", type=Path)
    ap.add_argument("--out", type=Path, help="write the report here as UTF-8 instead of printing it")
    args = ap.parse_args(argv)
    text = render(args.files)
    if args.out:
        args.out.write_text(text, encoding="utf-8")
    else:
        print(text)


if __name__ == "__main__":
    main()
