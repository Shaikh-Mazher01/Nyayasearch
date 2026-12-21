"""Checks data/mappings/subsection_map.json against the parsed Acts in data/processed/sections.jsonl.

    python -m scripts.verify_subsections            # report only
    python -m scripts.verify_subsections --strict   # exit 1 if anything is missing (for CI)

For every entry it checks that
  1. the new section exists in the index (e.g. BNS-318),
  2. when the entry names a subsection, e.g. 318(4), the section text contains a "(4)" marker,
  3. when the entry says punishment changed/unchanged, it prints the section text next to the claim so
     a person can read both (a script cannot judge legal meaning).

It NEVER sets verified:true. That stays a human decision after reading the official text.
Needs `python -m ingestion.run_ingest --parse-only` to have been run first.
"""
import argparse
import json
import re
import sys
from pathlib import Path

from app.config import get_settings
from enhancement.section_mapper import SUBSECTION_FILE, split_ref
from retrieval.docstore import DocStore


def check(sub_map: dict, docstore: DocStore) -> list[dict]:
    rows = []
    for old_act, block in sub_map.items():
        if old_act.startswith("_"):
            continue
        for old_ref, entries in block["map"].items():
            for e in entries:
                section, subsec = split_ref(e["new"])
                sec = docstore.find(block["new_act"], section)
                status, detail = "ok", ""
                if sec is None:
                    status, detail = "MISSING", f"{block['new_act']}-{section} is not in the index"
                elif subsec:
                    marker = subsec.split(")")[0] + ")"          # "(4)"
                    if not re.search(re.escape(marker), sec.text):
                        status, detail = "NO_MARKER", f"text of {sec.id} has no '{marker}'"
                rows.append({"old": f"{old_act} {old_ref}", "new": f"{block['new_act']} {e['new']}",
                             "status": status, "detail": detail, "verified": e.get("verified", False),
                             "text": sec.text if sec else ""})
    return rows


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--strict", action="store_true")
    ap.add_argument("--show-text", action="store_true", help="print the section text beside each entry")
    args = ap.parse_args()

    settings = get_settings()
    path = Path(settings.mapping_path).with_name(SUBSECTION_FILE)
    sub_map = json.loads(path.read_text(encoding="utf-8"))
    docstore = DocStore.load(settings.sections_path)
    if len(docstore) == 0:
        print("No sections found. Run: python -m ingestion.run_ingest --parse-only", file=sys.stderr)
        return 2

    rows = check(sub_map, docstore)
    bad = [r for r in rows if r["status"] != "ok"]
    for r in rows:
        mark = "ok " if r["status"] == "ok" else "ERR"
        print(f"{mark} {r['old']:<14} -> {r['new']:<12} verified={r['verified']!s:<5} {r['detail']}")
        if args.show_text and r["text"]:
            print("    " + r["text"][:600].replace("\n", " ") + (" [...]" if len(r["text"]) > 600 else ""))
    print(f"\n{len(rows)} entries, {len(bad)} problems, "
          f"{sum(1 for r in rows if r['verified'])} marked verified by a person.")
    return 1 if (bad and args.strict) else 0


if __name__ == "__main__":
    raise SystemExit(main())
