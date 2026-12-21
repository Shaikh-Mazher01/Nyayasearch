"""Amendment, omission and commencement information read from the ingested text (no outside facts)."""


def amendment_info(store, act: str, section: str) -> dict | None:
    p = store.find(act, section)
    if p is None:
        return None
    omitted = [x.id for x in store.all() if x.act_short == p.act_short and x.status == "omitted"]
    repeal = {"BNS": "BNS-358", "BNSS": "BNSS-531", "BSA": "BSA-170"}.get(p.act_short)
    return {
        "provision": p.id, "status": p.status, "commencement": p.commencement or None,
        "commencement_note": p.effective_date_note, "as_on": p.as_on or None, "as_on_raw": p.as_on_raw,
        "as_on_note": "" if p.as_on else "as-on date could not be read from the ingested text; see verification task V-ASON",
        "amendments": p.amendments,
        "amendment_history_status": "not recorded" if not p.amendments else "partial",
        "amendment_history_note": "The corpus is one 'as on' snapshot per Act. Historical versions and per-section amendment "
                                  "notes are not ingested yet (verification task V-AMEND).",
        "omitted_sections_in_act": omitted,
        "repeal_and_savings": ({"provision": repeal, "text": store.get(repeal).text_retrieval} if repeal and store.get(repeal) else None),
    }
