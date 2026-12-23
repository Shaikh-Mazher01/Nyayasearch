"""Side-by-side table of two version_probe runs, with WHY each check matters, WHERE it was fixed and HOW.

    python -m scripts.compare_versions docs/version_results/v2.0.json docs/version_results/v2.1.json \
        [--bench eval/benchmark/results/nyayasearch-full-pipeline-*.json] [--out docs/VERSION_COMPARISON.md]

Every cell comes from the JSON files the probes wrote: nothing is typed in by hand."""
import argparse
import json
from pathlib import Path

WHY = {
    "C1": ("control: this worked before and must still work", "legal/claims.py", "unchanged behaviour (regression guard)"),
    "C2": ("Hindi answers were deleted: word-overlap used [a-z] only, so Devanagari scored 0%", "legal/claims.py",
           "non-English answers get language-independent checks (citation, numbers) and a flag"),
    "C3": ("same bug for Hinglish: compared Hinglish words with English statute words", "legal/claims.py", "same fix as C2"),
    "C4": ("control: a wrong number must still be caught after the fix", "legal/claims.py", "numbers are checked in every language"),
    "C5": ("negation was invisible: 'is NOT punishable' passed as supported", "legal/claims.py",
           "negated claim needs a negation in the cited text (limits like 'not exceeding' are ignored)"),
    "C6": ("the sentence that states the mapping was stripped, so old->new answers lost their point", "legal/claims.py",
           "mapping sentences are matched against the crosswalk NOTES"),
    "C7": ("control: a wrong mapping must be rejected", "legal/claims.py", "number pair must appear in one crosswalk line"),
    "G1": ("12-digit order numbers were masked as Aadhaar", "guardrails/input_guard.py", "Verhoeff checksum or the word 'aadhaar' nearby"),
    "G2": ("control: real Aadhaar must still be masked", "guardrails/input_guard.py", "keyword rule keeps it masked"),
    "G3": ("'ignore ALL YOUR previous instructions' slipped through", "guardrails/input_guard.py", "regex allows several filler words"),
    "G4": ("'ignore your prior rules' slipped through", "guardrails/input_guard.py", "same regex fix"),
    "R1": ("reverse questions (new law -> old law) had no path and scored 1/11 in the benchmark", "enhancement/router.py, ipc_bns_mapper.py",
           "wants_reverse() + map_new_refs() + a mapping route"),
    "R2": ("'should I file a case?' was refused as case strategy", "enhancement/router.py", "only sue/plead/settle are refused"),
    "R3": ("control: 'should I sue?' must stay refused", "enhancement/router.py", "unchanged"),
    "S1": ("a client could forge the first X-Forwarded-For entry and dodge the rate limit", "app/middleware.py",
           "client = the Nth address from the RIGHT (TRUSTED_PROXY_HOPS)"),
    "P1": ("end-to-end: a correct Hindi answer came back as 'could not find'", "legal/claims.py + graph/nodes.py", "language passed to the validator"),
    "P2": ("end-to-end: the reverse-mapping answer was deleted", "graph/nodes.py", "reverse crosswalk notes reach the validator"),
    "P3": ("streaming showed the model's UNCHECKED text before the guard ran", "graph/pipeline.py", "tokens only with STREAM_DRAFT_TOKENS=true"),
}


def load(p):
    return json.loads(Path(p).read_text(encoding="utf-8"))


def table(old, new) -> list[str]:
    rows = ["| # | What was tested (real input) | v2.0 actual | v2.1 actual | Want | v2.0 | v2.1 | Why it matters | Where / how fixed |",
            "|---|---|---|---|---|---|---|---|---|"]
    newp = {p["id"]: p for p in new["probes"]}
    for o in old["probes"]:
        n = newp.get(o["id"], {})
        why, where, how = WHY.get(o["id"], ("", "", ""))
        mark = lambda p: "PASS" if p.get("passed") else "FAIL"  # noqa: E731
        rows.append(f"| {o['id']} | {o['what']} | `{o['actual']}` | `{n.get('actual', '?')}` | `{o['expected']}` | "
                    f"**{mark(o)}** | **{mark(n)}** | {why} | `{where}`: {how} |")
    return rows


def bench_section(path: Path) -> list[str]:
    d = load(path)
    run = d["runs"][0]
    down = {i for i, a in run["answers"].items() if "temporarily unavailable" in a["answer"]}
    cats: dict[str, list] = {}
    for it in run["items"]:
        cats.setdefault(it["category"], []).append(it)
    out = ["| Category | n | correct | outage answers | correct excluding outages |", "|---|---|---|---|---|"]
    for c, items in cats.items():
        ok, dn = sum(i["correct"] for i in items), sum(i["id"] in down for i in items)
        kept = [i for i in items if i["id"] not in down]
        out.append(f"| {c} | {len(items)} | {ok} | {dn} | {sum(i['correct'] for i in kept)}/{len(kept)} |")
    total, ok = len(run["items"]), sum(i["correct"] for i in run["items"])
    kept = [i for i in run["items"] if i["id"] not in down]
    ok2 = sum(i["correct"] for i in kept)
    out += [f"| **ALL** | **{total}** | **{ok} = {ok / total:.1%}** | **{len(down)}** | **{ok2}/{len(kept)} = {ok2 / len(kept):.1%}** |"]
    return out


def main(argv=None) -> str:
    ap = argparse.ArgumentParser()
    ap.add_argument("old"), ap.add_argument("new")
    ap.add_argument("--bench", type=Path, help="stored full-pipeline benchmark result (measured on v2.0)")
    ap.add_argument("--out", type=Path)
    args = ap.parse_args(argv)
    old, new = load(args.old), load(args.new)
    po, pn = sum(p["passed"] for p in old["probes"]), sum(p["passed"] for p in new["probes"])
    n = len(old["probes"])
    lines = [f"# Version comparison: {old['label']} (app {old['app_version']}) vs {new['label']} (app {new['app_version']})", "",
             f"Probes passed: **{old['label']} {po}/{n}** vs **{new['label']} {pn}/{n}**. Same inputs, same canned LLM text, real "
             "corpus and guards. Probes were chosen to test the bugs found in review, plus *control* rows that must keep "
             "passing: this proves the fixes work, not that overall answer quality is perfect.", ""] + table(old, new)
    if args.bench:
        lines += ["", f"## Stored live benchmark ({args.bench.name}, measured on {old['label']} with Groq)", ""] + bench_section(args.bench)
        lines += ["", "The live benchmark has **not** been re-run for v2.1 (needs a Groq key): `python -m eval.benchmark.run --system nyaya-api`."]
    text = "\n".join(lines) + "\n"
    if args.out:
        args.out.write_text(text, encoding="utf-8")
    else:
        print(text)
    return text


if __name__ == "__main__":
    main()
