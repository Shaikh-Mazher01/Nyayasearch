"""Versioned legal research API (/v1). No LLM is called here: every response is built from the ingested statutes,
crosswalk v2 and deterministic checks, and carries verification status and source information."""
from datetime import date
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel, Field

from app.security import require_api_key
from enhancement.section_mapper import split_ref
from legal.amendments import amendment_info
from legal.compare import compare_provisions
from legal.models import Provision
from legal.report import build_report, to_markdown
from legal.temporal import applicable_regime
from retrieval.bm25 import bm25_search
from retrieval.filters import SearchFilters

router = APIRouter(prefix="/v1", tags=["legal research v1"], dependencies=[Depends(require_api_key)])

NOT_ADVICE = "General legal information from ingested statutory text. Not legal advice; not a substitute for a lawyer."


class Page(BaseModel):
    items: list[dict]
    total: int
    page: int
    page_size: int
    pages: int


def legal(request: Request):
    s = request.app.state.services
    if getattr(s, "statutes", None) is None or getattr(s, "crosswalk", None) is None or len(s.statutes) == 0:
        raise HTTPException(503, "Legal data is not loaded: run python -m scripts.build_provisions and scripts.build_crosswalk")
    return s.statutes, s.crosswalk


def paginate(items: list, page: int, page_size: int) -> dict:
    total = len(items)
    start = (page - 1) * page_size
    return {"items": items[start:start + page_size], "total": total, "page": page, "page_size": page_size,
            "pages": max(1, -(-total // page_size))}


def provision_view(p: Provision, text: str = "retrieval", subsection: str | None = None) -> dict:
    out = {
        "id": p.id, "act": p.act_short, "act_name": p.act_name, "year": p.year, "act_kind": p.act_kind,
        "kind_label": {"central_act": "Central Act", "model_law": "MODEL LAW (template for States, not central legislation)",
                       "old_law": "Repealed/old law"}[p.act_kind],
        "section": p.section_no, "heading": p.heading, "status": p.status, "as_on": p.as_on or None, "as_on_raw": p.as_on_raw,
        "commencement": p.commencement or None, "commencement_note": p.effective_date_note,
        "verification_status": p.verification_status, "last_verified": p.last_verified or None,
        "source": p.source.model_dump(), "ocr_repairs": p.ocr_repairs, "ocr_suspects": p.ocr_suspects,
        "text_warning": ("This text contains OCR repairs/suspect tokens; compare with the official PDF before relying on exact wording."
                         if p.ocr_repairs or p.ocr_suspects else None),
        "disclaimer": NOT_ADVICE,
    }
    if subsection:
        sub = p.subsection(subsection)
        if sub is None:
            raise HTTPException(404, f"Subsection {subsection} of {p.id} is not isolated in the ingested text")
        out["subsection"] = sub.model_dump()
        out["text"] = sub.text
    else:
        out["text"] = p.text_original if text == "original" else p.text_retrieval
        out["subsections"] = [s.model_dump() for s in p.subsections]
        out["preamble"] = p.preamble
    return out


@router.get("/provisions/{act}/{section}")
async def get_provision(act: str, section: str, request: Request, subsection: str | None = None,
                        text: Literal["retrieval", "original"] = "retrieval",
                        as_of: date | None = Query(None, description="Legal date: warns if the Act was not yet in force")) -> dict:
    store, _ = legal(request)
    p = store.find(act, section)
    if p is None:
        raise HTTPException(404, f"{act.upper()} section {section} is not in the ingested statutes")
    out = provision_view(p, text, subsection)
    if as_of and p.commencement and as_of.isoformat() < p.commencement:
        out["temporal_warning"] = (f"As of {as_of}, {p.act_short} was not in force (draft commencement {p.commencement}). "
                                   f"See /v1/regime for the governing law.")
    return out


@router.get("/provisions", response_model=Page)
async def list_provisions(request: Request, act: str | None = None, q: str | None = Query(None, max_length=200),
                          page: int = Query(1, ge=1), page_size: int = Query(25, ge=1, le=100)) -> dict:
    store, _ = legal(request)
    rows = [p for p in store.all() if not act or p.act_short == act.upper()]
    if q:
        words = q.lower().split()
        rows = [p for p in rows if all(w in p.heading.lower() or w in p.section_no.lower() for w in words)]
    rows.sort(key=lambda p: (p.act_short, split_ref(p.section_no)[0].zfill(5), p.section_no))
    items = [{"id": p.id, "act": p.act_short, "section": p.section_no, "heading": p.heading, "status": p.status,
              "act_kind": p.act_kind} for p in rows]
    return paginate(items, page, page_size)


def _entry_view(e, store) -> dict:
    briefs = []
    for n in e.new:
        p = store.find(n["act"], split_ref(n["ref"])[0])
        briefs.append({**n, "heading": p.heading if p else None, "in_corpus": p is not None})
    return {"id": e.id, "old": e.old, "new": briefs, "status": e.status, "reason": e.reason,
            "verification_status": e.verification_status, "origin": e.origin, "machine_checks": e.machine_checks,
            "reported_changes_secondary": e.reported_changes, "content_hash": e.content_hash,
            "verification_note": {"unverified": "Candidate mapping only.",
                                  "machine_checked": "New-law side exists in the ingested text and its heading is similar. This is NOT legal verification.",
                                  "human_verified": "A named reviewer confirmed this entry against the official text."}[e.verification_status]}


@router.get("/crosswalk/old/{act}/{ref}")
async def crosswalk_old_to_new(act: str, ref: str, request: Request) -> dict:
    store, cw = legal(request)
    entries = cw.to_new(act, ref)
    return {"query": f"{act.upper()} {ref.upper()}", "found": bool(entries), "entries": [_entry_view(e, store) for e in entries],
            "message": None if entries else "No crosswalk entry. No equivalent is claimed (this is not the same as 'no equivalent exists').",
            "disclaimer": NOT_ADVICE}


@router.get("/crosswalk/new/{act}/{ref}")
async def crosswalk_new_to_old(act: str, ref: str, request: Request) -> dict:
    store, cw = legal(request)
    entries = cw.to_old(act, ref)
    return {"query": f"{act.upper()} {ref.upper()}", "found": bool(entries), "entries": [_entry_view(e, store) for e in entries],
            "message": None if entries else "No old-law counterpart recorded in the crosswalk (may be a new provision, or simply not yet mapped).",
            "disclaimer": NOT_ADVICE}


@router.get("/crosswalk", response_model=Page)
async def crosswalk_list(request: Request, old_act: str | None = None, status: str | None = None,
                         verification: str | None = None, page: int = Query(1, ge=1),
                         page_size: int = Query(25, ge=1, le=100)) -> dict:
    store, cw = legal(request)
    rows = [e for e in cw.entries if (not old_act or (e.old or {}).get("act") == old_act.upper())
            and (not status or e.status == status) and (not verification or e.verification_status == verification)]
    return paginate([_entry_view(e, store) for e in rows], page, page_size)


@router.get("/crosswalk-coverage")
async def crosswalk_coverage(request: Request) -> dict:
    _, cw = legal(request)
    return cw.coverage()


@router.get("/compare/{old_act}/{old_ref}")
async def compare(old_act: str, old_ref: str, request: Request,
                  focus: Literal["all", "mens_rea"] = "all") -> dict:
    store, cw = legal(request)
    entries = cw.to_new(old_act, old_ref)
    if not entries:
        raise HTTPException(404, f"No crosswalk entry for {old_act.upper()} {old_ref.upper()}; no comparison is possible")
    out = []
    for e in entries:
        for n in e.new or [{"act": "", "ref": ""}]:
            rep = compare_provisions(store, e, (e.old["act"], e.old["ref"]), (n["act"], n["ref"]))
            if focus == "mens_rea":
                insufficient = "insufficient_source_material" in rep.classes
                changed = None if insufficient else ("mens_rea" in rep.feature_differences)
                out.append({"entry_id": e.id, "old_terms": rep.old_features.get("mens_rea"), "new_terms": rep.new_features.get("mens_rea"),
                            "terms_set_differs": changed, "basis": "automated comparison of mens-rea vocabulary only; rewording alone is not flagged",
                            "classes": rep.classes, "legal_review": rep.legal_review,
                            "reported_changes_secondary": e.reported_changes, "verification_status": e.verification_status})
            else:
                out.append({"entry_id": e.id, "mapping_status": e.status, "verification_status": e.verification_status,
                            "comparison": rep.as_dict(), "reported_changes_secondary": e.reported_changes})
    return {"old": f"{old_act.upper()} {old_ref.upper()}", "results": out, "disclaimer": NOT_ADVICE}


@router.get("/reports/comparison/{old_act}/{old_ref}")
async def comparison_report(old_act: str, old_ref: str, request: Request, format: Literal["json", "md"] = "json"):
    store, cw = legal(request)
    rep = build_report(store, cw, old_act, old_ref)
    return PlainTextResponse(to_markdown(rep), media_type="text/markdown") if format == "md" else rep


ELECTRONIC_PACK = ["BSA-2", "BSA-39", "BSA-57", "BSA-58", "BSA-61", "BSA-62", "BSA-63", "BNSS-94", "BNSS-105"]


@router.get("/topics/electronic-evidence")
async def electronic_evidence(request: Request) -> dict:
    store, cw = legal(request)
    provs = [store.get(i) for i in ELECTRONIC_PACK]
    present = [p for p in provs if p]
    bsa63 = store.get("BSA-63")
    certificate = None
    if bsa63 and bsa63.subsection("(4)"):
        sub = bsa63.subsection("(4)")
        certificate = {"provision": "BSA-63(4)", "text": sub.text, "clauses": [c.model_dump() for c in sub.clauses],
                       "warning": "Certificate particulars as ingested; BSA 63 contains OCR damage: check the official PDF and the schedule/form it refers to."}
    return {"topic": "electronic evidence", "provisions": [provision_view(p) for p in present],
            "missing_from_corpus": [i for i, p in zip(ELECTRONIC_PACK, provs) if p is None],
            "certificate_requirement": certificate,
            "old_law_equivalents": [_entry_view(e, store) for e in cw.to_old("BSA", "63") + cw.to_old("BSA", "62")],
            "limitations": ["Schedule/form text referred to in BSA 63(4) is not ingested.",
                            "Case law on certificates is not in the corpus and is not stated.", NOT_ADVICE]}


@router.get("/amendments/{act}/{section}")
async def amendments(act: str, section: str, request: Request) -> dict:
    store, _ = legal(request)
    info = amendment_info(store, act, section)
    if info is None:
        raise HTTPException(404, f"{act.upper()} section {section} is not in the ingested statutes")
    return info


@router.get("/regime")
async def regime(request: Request, offence_date: date) -> dict:
    store, _ = legal(request)
    return applicable_regime(offence_date, store)


ISSUE_RULES = [
    ("cheating / dishonest inducement", ("cheat", "fraud", "deceiv", "scam", "dhokha", "thag"), ["BNS-318", "BNS-319", "ITA-66D"]),
    ("forgery / false documents", ("forg", "fake document", "fake certificate", "false document", "jaali", "forged"), ["BNS-335", "BNS-336", "BNS-338", "BNS-340"]),
    ("criminal breach of trust", ("entrust", "misappropriat", "breach of trust", "embezzl"), ["BNS-316"]),
    ("electronic evidence", ("whatsapp", "email", "e-mail", "screenshot", "cctv", "electronic", "digital", "server log", "hash"), ["BSA-61", "BSA-62", "BSA-63"]),
    ("production of documents / search", ("search", "seiz", "produce document", "summons to produce"), ["BNSS-94", "BNSS-105", "BNSS-185"]),
    ("FIR and investigation", ("fir ", "police refus", "register a complaint", "first information"), ["BNSS-173", "BNSS-175", "BNSS-176"]),
]


class ScenarioIn(BaseModel):
    facts: str = Field(min_length=10, max_length=2000)
    offence_date: date | None = None


@router.post("/scenario")
async def scenario(body: ScenarioIn, request: Request) -> dict:
    """Deterministic triage: issue tags and CANDIDATE provisions with matched evidence. Not an analysis of the case."""
    store, _ = legal(request)
    from guardrails.input_guard import mask_pii
    facts = mask_pii(body.facts)[0]
    low = facts.lower()
    issues = []
    for name, kws, ids in ISSUE_RULES:
        hit = [k for k in kws if k in low]
        if hit:
            issues.append({"issue": name, "matched_terms": hit,
                           "candidate_provisions": [{"id": i, "heading": store.get(i).heading} for i in ids if store.get(i)]})
    bm25 = request.app.state.services.retriever.bm25
    hits = bm25_search(bm25, facts, 8, SearchFilters())
    out = {"issues": issues, "text_search_candidates": [
        {"id": h.section_id, "heading": store.get(h.section_id).heading if store.get(h.section_id) else None, "score": round(h.score, 3)}
        for h in hits], "regime": applicable_regime(body.offence_date, None) if body.offence_date else None,
        "limitations": ["Candidates are keyword/BM25 matches, not a determination that any provision applies.",
                        "Facts are not tested against the legal ingredients; each ingredient must be proved.",
                        "Not legal advice. Consult a lawyer or your District Legal Services Authority (nalsa.gov.in)."]}
    return out


@router.get("/review/queue", response_model=Page)
async def review_queue(request: Request, page: int = Query(1, ge=1), page_size: int = Query(25, ge=1, le=100)) -> dict:
    store, cw = legal(request)
    rank = {"unverified": 0, "machine_checked": 1, "human_verified": 2}
    todo = sorted((e for e in cw.entries if e.verification_status != "human_verified"),
                  key=lambda e: (rank[e.verification_status], e.id))
    items = [{"entry": e.id, "label": e.label, "status": e.status, "verification_status": e.verification_status,
              "checks_failed": [c["check"] for c in e.machine_checks if not c["passed"]], "content_hash": e.content_hash,
              "needed": "Compare old and new wording with the official text; record decision in data/review/crosswalk_reviews.jsonl"}
             for e in todo]
    return paginate(items, page, page_size)
