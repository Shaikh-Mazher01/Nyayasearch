"""Reports OCR damage in the ingested statute text. python -m scripts.ocr_audit [--json]
Read-only: lists logged repairs (data/review/ocr_corrections.jsonl) and remaining suspect tokens per Act."""
import argparse
import collections
import json

from legal.statutes import StatuteStore


def audit() -> dict:
    st = StatuteStore.load()
    per = collections.defaultdict(lambda: {"provisions": 0, "with_repairs": 0, "repairs": 0, "with_suspects": 0, "suspect_tokens": 0})
    worst = []
    for p in st.all():
        a = per[p.act_short]
        a["provisions"] += 1
        a["with_repairs"] += bool(p.ocr_repairs)
        a["repairs"] += len(p.ocr_repairs)
        a["with_suspects"] += bool(p.ocr_suspects)
        a["suspect_tokens"] += len(p.ocr_suspects)
        if p.ocr_repairs or p.ocr_suspects:
            worst.append((len(p.ocr_repairs) + len(p.ocr_suspects), p.id))
    return {"per_act": dict(per), "most_affected": [i for _, i in sorted(worst, reverse=True)[:15]],
            "note": "Every repair is pending human sign-off; original text is preserved in text_original."}


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", action="store_true")
    r = audit()
    if ap.parse_args().json:
        print(json.dumps(r, indent=1))
    else:
        for k, v in r["per_act"].items():
            print(f"{k:5} {v}")
        print("most affected:", ", ".join(r["most_affected"]))
