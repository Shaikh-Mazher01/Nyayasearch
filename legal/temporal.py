"""Legal-date awareness. Which regime governs depends on WHEN the offence/event happened.

Commencement dates below are DRAFT facts (see docs/DATA_VERIFICATION.md task V-COMM-1); the savings clause text is read
from the ingested BNS/BNSS/BSA repeal provisions, not asserted from memory."""
from datetime import date

NEW_CRIMINAL_LAWS_COMMENCEMENT = date(2024, 7, 1)
REPEAL_PROVISIONS = {"BNS": ("BNS-358", "IPC"), "BNSS": ("BNSS-531", "CRPC"), "BSA": ("BSA-170", "IEA")}


def applicable_regime(event_date: date, store=None) -> dict:
    new = event_date >= NEW_CRIMINAL_LAWS_COMMENCEMENT
    out = {
        "event_date": event_date.isoformat(), "commencement_used": NEW_CRIMINAL_LAWS_COMMENCEMENT.isoformat(),
        "commencement_status": "draft: not yet checked against the Gazette notification",
        "substantive_law": "BNS (Bharatiya Nyaya Sanhita)" if new else "IPC (Indian Penal Code, 1860)",
        "procedure": "BNSS" if new else "CrPC (for investigations/trials begun before commencement; see savings)",
        "evidence": "BSA" if new else "Indian Evidence Act, 1872 (see savings)",
        "caveats": ["Procedure and evidence rules can follow the date of the proceeding rather than the date of the offence; "
                    "pending cases are governed by the savings clauses.", "This is a screening rule, not a legal conclusion."],
        "savings_text": {},
    }
    if store is not None:
        for short, (pid, _) in REPEAL_PROVISIONS.items():
            p = store.get(pid)
            if p:
                out["savings_text"][pid] = p.text_retrieval
    return out
