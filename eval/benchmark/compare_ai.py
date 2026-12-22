"""Head-to-head framework (NyayaSearch vs ChatGPT / Claude / Gemini / others). NOTHING IN THIS REPO HAS RUN IT against an external AI.

Protocol
  1. `export-questions`: writes questions.jsonl (id, question) plus the fixed prompt (systems.PROMPT) and the legal cutoff date.
     Paste each question into a FRESH chat of each product (same date, same prompt, web search off or on, recorded in the
     manifest), at least 3 repeats. Save answers as <system>.jsonl rows {"id","answer","citations","latency_ms"}.
  2. `blind-packet`: shuffles every (item, system, repeat) answer, strips system identity, writes packet.jsonl for human
     raters and key.json (kept by the coordinator, not shared with raters).
  3. Raters score packet.jsonl with the item rubric; `unblind` joins scores to systems; the automatic scorer is run on the
     same answers via `run --system replay`.
  4. Report per-category differences with CIs. A system that is better in one category is not 'better' in general.
Pre-registered: no claim of superiority unless the paired difference CI excludes 0 on >=100 items and raters were blinded."""
import argparse
import json
import random
from pathlib import Path

from eval.benchmark.questions import ITEMS
from eval.benchmark.systems import PROMPT


def export_questions(out: Path):
    out.mkdir(parents=True, exist_ok=True)
    (out / "questions.jsonl").write_text("\n".join(json.dumps({"id": i.id, "question": i.question}, ensure_ascii=False) for i in ITEMS), encoding="utf-8")
    (out / "manifest.json").write_text(json.dumps({"prompt": PROMPT, "legal_cutoff": "2026-12-18", "repeats_required": 3,
                                                  "record": ["product", "model/version", "date", "web search on/off", "temperature if known"]}, indent=1))


def blind_packet(answer_files: list[Path], out: Path, seed: int = 7):
    rows, key = [], {}
    for f in answer_files:
        for line in f.read_text(encoding="utf-8").splitlines():
            r = json.loads(line)
            rows.append({"system": f.stem, **r})
    rng = random.Random(seed)
    rng.shuffle(rows)
    packet = []
    for n, r in enumerate(rows, 1):
        bid = f"A{n:05d}"
        key[bid] = {"system": r["system"], "id": r["id"]}
        packet.append({"blind_id": bid, "item": r["id"], "answer": r["answer"]})
    out.mkdir(parents=True, exist_ok=True)
    (out / "packet.jsonl").write_text("\n".join(json.dumps(p, ensure_ascii=False) for p in packet), encoding="utf-8")
    (out / "key.json").write_text(json.dumps(key, indent=1))


def unblind(scores: Path, key: Path) -> dict:
    k = json.loads(key.read_text())
    per: dict[str, list[float]] = {}
    for line in scores.read_text().splitlines():
        s = json.loads(line)
        per.setdefault(k[s["blind_id"]]["system"], []).append(float(s["score"]))
    return {sys_: {"n": len(v), "mean": round(sum(v) / len(v), 3)} for sys_, v in per.items()}


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    e = sub.add_parser("export-questions")
    e.add_argument("--out", default="eval/benchmark/comparison")
    b = sub.add_parser("blind-packet")
    b.add_argument("files", nargs="+")
    b.add_argument("--out", default="eval/benchmark/comparison")
    u = sub.add_parser("unblind")
    u.add_argument("scores")
    u.add_argument("key")
    a = ap.parse_args()
    if a.cmd == "export-questions":
        export_questions(Path(a.out))
    elif a.cmd == "blind-packet":
        blind_packet([Path(x) for x in a.files], Path(a.out))
    else:
        print(json.dumps(unblind(Path(a.scores), Path(a.key)), indent=1))
