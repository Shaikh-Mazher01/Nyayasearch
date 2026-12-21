"""Structured old-law versus new-law report (JSON + Markdown). Generated from data, never from an LLM."""
from legal.compare import compare_provisions


def build_report(store, crosswalk, old_act: str, old_ref: str) -> dict:
    entries = crosswalk.to_new(old_act, old_ref)
    items = []
    for e in entries:
        o = e.data["old"]
        for n in e.new or [None]:
            if n is None:
                rep = compare_provisions(store, e, (o["act"], o["ref"]), ("", ""))
            else:
                rep = compare_provisions(store, e, (o["act"], o["ref"]), (n["act"], n["ref"]))
            items.append({"entry_id": e.id, "status": e.status, "verification": e.verification_status,
                          "reason": e.reason, "machine_checks": e.machine_checks,
                          "reported_changes_secondary": e.reported_changes, "comparison": rep.as_dict()})
    return {"old": f"{old_act.upper()} {old_ref.upper()}", "entries": items,
            "disclaimer": "Automated comparison. Not legally reviewed unless a reviewer record is shown. Not legal advice."}


def to_markdown(report: dict) -> str:
    lines = [f"# Old law vs new law: {report['old']}", "", f"> {report['disclaimer']}", ""]
    if not report["entries"]:
        lines.append("No crosswalk entry exists for this provision. **No mapping is claimed.**")
    for it in report["entries"]:
        c = it["comparison"]
        lines += [f"## {c['old_ref']}  →  {c['new_ref'] or '(none)'}", "",
                  f"- Mapping status: **{it['status']}** · verification: **{it['verification']}**",
                  f"- Classification: {', '.join(c['classes'])}", f"- Reason for mapping: {it['reason']}", "",
                  "### OLD PROVISION", c["old_extract"] or "_Not available in the ingested sources._", "",
                  "### NEW PROVISION", c["new_extract"][:3000] or "_Not available._", "", "### COMPARISON"]
        if c["differences"]:
            lines += [f"- `{d['op']}`: “{d['old']}” → “{d['new']}”" for d in c["differences"][:25]]
        else:
            lines.append("_No word-level differences, or comparison not possible (see classification)._")
        if c["similarity"] is not None:
            lines.append(f"\nNormalised-text similarity: {c['similarity']}")
        lines += ["", "### LEGAL IMPACT (automated, not a legal reading)"] + [f"- {x}" for x in c["legal_impact"]] \
            + ([] if c["legal_impact"] else ["- None can be stated from the available sources."])
        lines += ["", "### SOURCE", f"- old: {c['sources'].get('old', 'not ingested')}", f"- new: {c['sources'].get('new', 'not ingested')}",
                  "", f"### CONFIDENCE\nEvidence level: **{c['evidence_level']}** — " + "; ".join(c["evidence_reasons"]), ""]
        if it["reported_changes_secondary"]:
            lines += ["### Secondary-source claims (unreviewed)", f"`{it['reported_changes_secondary']}`", ""]
    return "\n".join(lines)
