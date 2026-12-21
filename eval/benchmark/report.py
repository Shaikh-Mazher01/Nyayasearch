"""python -m eval.benchmark.report results/<file>.json [more.json ...] > report.md
Every number comes from the results files. Nothing is typed in by hand."""
import json
import sys
from pathlib import Path


def render(paths: list[Path]) -> str:
    out = ["# NyayaSearch benchmark report (generated)", "",
           "> Gold answers are author-drafted and **pending legal review**. Scores are deterministic regex/reference checks, "
           "not expert grading. Faithfulness and completeness are not measured. Treat as an engineering regression signal, not a legal accuracy claim.", ""]
    for p in paths:
        d = json.loads(Path(p).read_text(encoding="utf-8"))
        m, run = d["meta"], d["runs"][0]
        a = run["aggregate"]
        out += [f"## {m['system'].get('name', '?')} ({Path(p).name})", "",
                f"- Date (UTC): {m['date_utc']}; dataset `{m['dataset']['hash']}` ({m['dataset']['items']} items, {m['dataset']['review']}); repeats: {m['repeats']}",
                f"- Command: `{m['command']}`",
                f"- Accuracy (score>=0.8 and no bad claim): **{a['correct']}/{a['n_items']} = {a['accuracy']:.1%}**, Wilson 95% CI {a['accuracy_ci95_wilson']}",
                f"- Mean score {a['mean_score']} (bootstrap 95% CI {a['mean_score_ci95_bootstrap']})",
                f"- Bad-claim rate {a['bad_claim_rate']['rate']:.1%} (CI {a['bad_claim_rate']['ci95_wilson']})",
                f"- Abstention accuracy on abstain/clarify items: {a['abstention']['accuracy']} (n={a['abstention']['n']}); false-abstention rate on answerable items: {a['false_abstention_rate']['rate']} (n={a['false_abstention_rate']['n']})",
                f"- Mapping pairs: {a['mapping_pair_precision_recall']}", f"- Retrieval: {a['retrieval']}",
                f"- Latency ms: {a['latency_ms']}; cost: {a['cost_usd']}", "",
                "| Category | n | correct | mean score | Wilson 95% CI |", "|---|---|---|---|---|"]
        for c, v in a["by_category"].items():
            out.append(f"| {c} | {v['n']} | {v['correct']} | {v['mean_score']} | {v['accuracy_ci95_wilson']} |")
        out += ["", "Not measured: " + "; ".join(a["not_measured"]), ""]
    return "\n".join(out)


if __name__ == "__main__":
    print(render([Path(x) for x in sys.argv[1:]]))
