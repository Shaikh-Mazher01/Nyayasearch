"""sections.jsonl -> data/statutes/provisions.jsonl   (python -m scripts.build_provisions)

* text_original  = the text exactly as it sits in sections.jsonl (the raw PDF text is not archived in v1.3)
* text_retrieval = text_original + logged OCR repairs (legal/ocr.py); the repairs are also written to
                   data/review/ocr_corrections.jsonl for a person to accept or reject
* subsections    = structural split, no wording changed
Commencement dates are recorded as 'draft' facts: they stay unverified until a person compares them with the Gazette."""
import json
from pathlib import Path

from legal.models import Provision, SourceRef
from legal.ocr import _lower_counts, build_vocab, repair_text
from legal.statutes import PROVISIONS_PATH, ROOT, parse_as_on, sha256
from legal.subsections import parse_subsections

KIND = {"MTA": "model_law", "IPC": "old_law", "CRPC": "old_law", "IEA": "old_law"}
# Draft commencement facts (NOT verified against the Gazette; see docs/DATA_VERIFICATION.md task V-COMM-*)
COMMENCEMENT = {"BNS": "2024-07-01", "BNSS": "2024-07-01", "BSA": "2024-07-01", "ITA": "2000-10-17",
                "CPA": "2020-07-20", "RTI": "2005-10-12"}


def build(sections_path: Path = ROOT / "data/processed/sections.jsonl", out: Path = PROVISIONS_PATH,
          review_out: Path = ROOT / "data/review/ocr_corrections.jsonl") -> dict:
    rows = [json.loads(l) for l in sections_path.read_text(encoding="utf-8").splitlines() if l.strip()]
    low = _lower_counts(build_vocab(r["text"] for r in rows))
    provisions, corrections, with_subs, bad_dates = [], [], 0, 0
    for r in rows:
        fixed, repairs, suspects = repair_text(r["text"], low)
        pre, subs = parse_subsections(r["text"])
        with_subs += bool(subs)
        as_on = parse_as_on(r.get("as_on", ""))
        bad_dates += (not as_on)
        p = Provision(
            id=r["id"], act_short=r["short"], act_name=r["act_name"], year=r["year"],
            act_kind=KIND.get(r["short"], "central_act"), section_no=r["section_no"], heading=r["title"],
            text_original=r["text"], text_retrieval=fixed, ocr_repairs=repairs, ocr_suspects=suspects,
            preamble=pre, subsections=subs, status=r.get("status", "in_force"),
            commencement=COMMENCEMENT.get(r["short"], ""),
            effective_date_note="draft: recorded without a Gazette check" if r["short"] in COMMENCEMENT else
            ("model law: no commencement; each State adopts it" if r["short"] == "MTA" else ""),
            as_on_raw=r.get("as_on", ""), as_on=as_on,
            source=SourceRef(authority="India Code (as ingested)", document=r.get("source_file", ""),
                             version_date=r.get("as_on", ""), sha256=sha256(r["text"]),
                             page="not recorded in v1.3"),
            verification_status="unverified")
        provisions.append(p)
        corrections += [{"provision": p.id, **x} for x in repairs]
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(p.model_dump_json() for p in provisions) + "\n", encoding="utf-8")
    review_out.parent.mkdir(parents=True, exist_ok=True)
    review_out.write_text("\n".join(json.dumps(c, ensure_ascii=False) for c in corrections) + "\n", encoding="utf-8")
    return {"provisions": len(provisions), "with_subsections": with_subs, "ocr_repairs_logged": len(corrections),
            "provisions_with_repairs": sum(bool(p.ocr_repairs) for p in provisions),
            "provisions_with_unrepaired_suspects": sum(bool(p.ocr_suspects) for p in provisions),
            "unparseable_as_on": bad_dates}


if __name__ == "__main__":
    print(json.dumps(build(), indent=1))
