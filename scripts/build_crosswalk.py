"""Builds data/mappings/crosswalk_v2.json from: engineering seed + legacy section_map + legacy subsection_map.
Runs machine checks against data/statutes/provisions.jsonl.   python -m scripts.build_crosswalk"""
import json
import re
from pathlib import Path

from enhancement.section_mapper import split_ref
from legal.crosswalk import CROSSWALK_PATH, OLD_ACTS, OLD_NAMES
from legal.statutes import StatuteStore
from scripts.crosswalk_seed import CRPC, IEA, IPC

ROOT = Path(__file__).resolve().parent.parent
STATUS = {"d": "direct_equivalent", "p": "partial_equivalent", "m": "multiple_corresponding", "c": "consolidated",
          "s": "split", "x": "modified", "n": "new_provision", "z": "no_direct_equivalent"}
STOP = {"of", "the", "to", "or", "and", "in", "a", "an", "by", "for", "on", "as", "is", "be", "when", "etc", "with",
        "any", "which", "such", "that", "his", "her", "their", "its", "at", "from", "than", "not", "offence", "offences"}
GENERIC = ("The section number, heading and subject were recorded from secondary knowledge; "
           "a reviewer must confirm against the official text.")


def tokens(s: str) -> set[str]:
    return {w.rstrip("s") for w in re.findall(r"[a-z]+", s.lower()) if w not in STOP and len(w) > 2}


def similar(a: str, b: str) -> tuple[bool, float]:
    ta, tb = tokens(a), tokens(b)
    if not ta or not tb:
        return False, 0.0
    inter = len(ta & tb)
    jac, cont = inter / len(ta | tb), inter / min(len(ta), len(tb))
    return (jac >= 0.5 or cont >= 0.7), round(max(jac, cont), 2)


def parse_seed(block: str):
    for line in block.strip().splitlines():
        f = [x.strip() for x in line.split("|")]
        if len(f) < 6:
            continue
        yield {"old_act": f[0], "old_ref": f[1], "old_heading": f[2], "new_act": f[3], "new_ref": f[4],
               "status": STATUS[f[5]], "reason": f[6] if len(f) > 6 and f[6] else ""}


def checks_for(store: StatuteStore, row: dict) -> list[dict]:
    out = []
    if not row["new_act"]:
        return out
    sec, sub = split_ref(row["new_ref"])
    p = store.find(row["new_act"], sec)
    out.append({"check": "new_provision_in_corpus", "passed": p is not None, "detail": f"{row['new_act']}-{sec}"})
    if p is None:
        return out
    if sub:
        out.append({"check": "new_subsection_in_corpus", "passed": p.subsection(sub) is not None,
                    "detail": f"{p.id}{sub}"})
    if row.get("old_heading"):
        ok, score = similar(row["old_heading"], p.heading)
        out.append({"check": "heading_similarity", "passed": ok,
                    "detail": f"old '{row['old_heading'][:60]}' vs new '{p.heading[:60]}' score={score}"})
    return out


def main() -> dict:
    store = StatuteStore.load()
    legacy = json.loads((ROOT / "data/mappings/section_map.json").read_text(encoding="utf-8"))
    sub = json.loads((ROOT / "data/mappings/subsection_map.json").read_text(encoding="utf-8"))
    rows = [r for blk in (IPC, CRPC, IEA) for r in parse_seed(blk)]
    entries, seen, conflicts = [], set(), []

    def reported(old_act, old_ref, new_ref):
        blk = (sub.get(old_act) or {}).get("map", {})
        for key in (old_ref, split_ref(old_ref)[0]):
            for e in blk.get(key, []):
                if e["new"].upper() == new_ref.upper():
                    return {k: e.get(k) for k in ("topic", "ingredients_changed", "mens_rea_changed",
                            "punishment_old", "punishment_new", "punishment_changed", "note")} | {
                            "source": "secondary sources (unreviewed); null = not reviewed, not 'no change'"}
        return None

    for r in rows:
        old = {"act": r["old_act"], "ref": r["old_ref"], "heading": r["old_heading"]} if r["old_act"] != "NEW" else None
        new = [{"act": r["new_act"], "ref": r["new_ref"]}] if r["new_act"] else []
        checks = checks_for(store, r)
        passed = bool(checks) and all(c["passed"] for c in checks) and r["status"] != "no_direct_equivalent"
        if r["status"] == "no_direct_equivalent":
            words = tokens(r["old_heading"])
            hits = [p.id for p in store.all() if p.act_short == "BNS" and words & tokens(p.heading)]
            checks.append({"check": "no_new_heading_contains_old_terms", "passed": not hits,
                           "detail": f"terms {sorted(words)}; BNS headings sharing terms: {hits[:5]}"})
        legacy_new = (legacy.get(r["old_act"]) or {}).get("map", {}).get(split_ref(r["old_ref"])[0])
        if legacy_new and r["new_act"]:
            agree = split_ref(r["new_ref"])[0] in legacy_new
            checks.append({"check": "agrees_with_v1_3_section_map", "passed": agree, "detail": f"v1.3 says {legacy_new}"})
            if not agree:
                conflicts.append({"old": f"{r['old_act']} {r['old_ref']}", "seed": r["new_ref"], "v1_3": legacy_new})
                passed = False
        eid = f"{r['old_act'] or 'NEW'}-{r['old_ref'] or ''}>{r['new_act']}-{r['new_ref']}".strip("-")
        e = {"id": eid, "old": old, "new": new, "status": r["status"],
             "reason": r["reason"] or GENERIC, "origin": "engineering_seed",
             "references": [{"kind": "ingested_text", "provision": f"{r['new_act']}-{split_ref(r['new_ref'])[0]}",
                             "subsection": split_ref(r["new_ref"])[1]}] if r["new_act"] else [],
             "reported_changes": reported(r["old_act"], r["old_ref"], r["new_ref"]) if r["new_act"] else None,
             "machine_checks": checks, "machine_passed": passed,
             "verification_status": "machine_checked" if passed else "unverified"}
        entries.append(e)
        seen.add((r["old_act"], split_ref(r["old_ref"])[0]))

    # legacy entries not covered by the seed: keep, but only as not_yet_verified
    for old_act, blk in legacy.items():
        if old_act.startswith("_"):
            continue
        for old_sec, news in blk["map"].items():
            if (old_act, old_sec) in seen:
                continue
            row = {"new_act": blk["new_act"], "new_ref": news[0], "old_heading": ""}
            checks = checks_for(store, row)
            for n in news[1:]:
                checks += checks_for(store, {"new_act": blk["new_act"], "new_ref": n, "old_heading": ""})
            entries.append({
                "id": f"{old_act}-{old_sec}>{blk['new_act']}-{'+'.join(news)}",
                "old": {"act": old_act, "ref": old_sec, "heading": ""},
                "new": [{"act": blk["new_act"], "ref": n} for n in news], "status": "not_yet_verified",
                "reason": "Carried over from the v1.3 section map (title match / comparison-PDF extraction). "
                          "No old-law heading recorded; no reviewer record. " + blk.get("notes", {}).get(old_sec, ""),
                "origin": "legacy_section_map",
                "references": [{"kind": "ingested_text", "provision": f"{blk['new_act']}-{n}", "subsection": ""} for n in news],
                "reported_changes": None, "machine_checks": checks, "machine_passed": False,
                "verification_status": "unverified"})
    # legacy subsection entries with no seed row (e.g. IEA 65B(4))
    have_old = {(e["old"] or {}).get("act", "") + "|" + (e["old"] or {}).get("ref", "") for e in entries}
    for old_act, blk in sub.items():
        if old_act.startswith("_"):
            continue
        for old_ref, lst in blk["map"].items():
            for x in lst:
                key = f"{old_act}|{old_ref}"
                already = any((e["old"] or {}).get("act") == old_act and split_ref((e["old"] or {}).get("ref", ""))[0] ==
                              split_ref(old_ref)[0] and any(n["ref"].upper() == x["new"].upper() for n in e["new"])
                              for e in entries)
                if already or key in have_old and split_ref(old_ref)[1] == "":
                    continue
                row = {"new_act": blk["new_act"], "new_ref": x["new"], "old_heading": x.get("topic", "")}
                checks = checks_for(store, row)
                entries.append({
                    "id": f"{old_act}-{old_ref}>{blk['new_act']}-{x['new']}",
                    "old": {"act": old_act, "ref": old_ref, "heading": x.get("topic", "")},
                    "new": [{"act": blk["new_act"], "ref": x["new"]}], "status": "not_yet_verified",
                    "reason": "Subsection-level entry from the v1.3 subsection map (secondary sources).",
                    "origin": "legacy_subsection_map",
                    "references": [{"kind": "ingested_text", "provision": f"{blk['new_act']}-{split_ref(x['new'])[0]}",
                                    "subsection": split_ref(x["new"])[1]}],
                    "reported_changes": reported(old_act, old_ref, x["new"]),
                    "machine_checks": checks, "machine_passed": False, "verification_status": "unverified"})
    entries.sort(key=lambda e: (((e["old"] or {}).get("act", "ZZ")), split_ref((e["old"] or {}).get("ref", ""))[0].zfill(5), e["id"]))
    meta = {"schema": 2, "note": "Candidate crosswalk. Nothing in this file is human_verified; see legal/review.py.",
            "old_acts": OLD_NAMES, "new_acts": OLD_ACTS, "conflicts_with_v1_3": conflicts}
    CROSSWALK_PATH.write_text(json.dumps({"_meta": meta, "entries": entries}, indent=1, ensure_ascii=False), encoding="utf-8")
    from collections import Counter
    return {"entries": len(entries), "origin": dict(Counter(e["origin"] for e in entries)),
            "verification": dict(Counter(e["verification_status"] for e in entries)),
            "failed_checks": [(e["id"], c["check"], c["detail"][:110]) for e in entries for c in e["machine_checks"]
                              if not c["passed"] and e["origin"] == "engineering_seed"],
            "conflicts": conflicts}


if __name__ == "__main__":
    print(json.dumps(main(), indent=1, ensure_ascii=False))
