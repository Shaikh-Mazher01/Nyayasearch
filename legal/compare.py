"""Legal change detection: automated comparison of an old provision and its new counterpart.

Two layers, kept apart on purpose:
  1. AUTOMATED: feature extraction (mens-rea vocabulary, punishment, time limits, evidence terms, exceptions) and an
     exact word-level diff. Deterministic, reproducible, no LLM.
  2. LEGAL INTERPRETATION: always reported as `not_legally_reviewed` unless a reviewer record exists. The "legal impact"
     lines are templates describing which extracted feature differs; they are not a reading of the law.

Rules enforced by the code (and by tests):
  * missing old or new text            -> insufficient_source_material (never a guess)
  * crosswalk says no direct equivalent -> no_direct_equivalent
  * mens rea is flagged only when the SET of mens-rea terms differs, never because a sentence was reworded
  * identical normalised text is the only route to no_material_change_identified; any other textual difference is
    `partially_changed` with the exact diff, unless a feature difference gives a more specific class
  * confidence is categorical and lists its reasons; it is not a probability"""
import difflib
import re
from dataclasses import asdict, dataclass, field

NUM = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
       "eleven": 11, "twelve": 12, "fourteen": 14, "fifteen": 15, "twenty": 20, "thirty": 30, "forty": 40,
       "fifty": 50, "sixty": 60, "seventy": 70, "eighty": 80, "ninety": 90, "hundred": 100}

MENS_REA_TERMS = {
    "intention": r"\bintention(?:ally)?\b",
    "knowledge": r"\bknow(?:s|ing|ingly|ledge)?\b",
    "dishonesty": r"\bdishonest(?:ly)?\b",
    "fraud": r"\bfraudulent(?:ly)?\b",
    "reason_to_believe": r"\breason to believe\b",
    "negligence": r"\b(?:rash(?:ly)?|negligen(?:t|ce|tly))\b",
    "malice": r"\bmalic(?:e|ious(?:ly)?)\b",
    "voluntarily": r"\bvoluntar(?:y|ily)\b",
}
EVIDENCE_TERMS = {
    "certificate": r"\bcertificate\b", "expert": r"\bexpert\b", "electronic_record": r"\belectronic (?:or digital )?records?\b",
    "computer_output": r"\bcomputer output\b", "primary_evidence": r"\bprimary evidence\b",
    "secondary_evidence": r"\bsecondary evidence\b", "admissible": r"\badmissible\b", "presumption": r"\bpresum\w+\b",
    "burden_of_proof": r"\bburden of proof\b", "hash": r"\bhash\b", "oath_or_affirmation": r"\b(?:oath|affirmation)\b",
}
PROCEDURE_TERMS = {
    "warrant": r"\bwarrants?\b", "summons": r"\bsummons\b", "magistrate": r"\bmagistrate\b",
    "police_report": r"\bpolice report\b|\breport of (?:a )?police officer\b", "written": r"\bin writing\b|\bwritten\b",
    "recording": r"\baudio[- ]video\b|\brecord(?:ed|ing)\b", "consent": r"\bconsent\b",
    "notice": r"\bnotice\b", "sanction": r"\bsanction\b", "cognizance": r"\bcognizance\b",
}


def _num(tok: str) -> int | None:
    tok = tok.lower().strip()
    if tok.isdigit():
        return int(tok)
    parts = tok.replace("-", " ").split()
    if all(p in NUM for p in parts) and parts:
        total = 0
        for p in parts:
            total = total * NUM[p] if (p == "hundred" and total) else total + NUM[p]
        return total
    return None


def normalise(text: str) -> list[str]:
    """Words only: lower-case, punctuation, section numbering and statute names removed so reordering of
    numbering or a changed Act name is not counted as a change of substance."""
    t = re.sub(r"\b(?:sub-)?sections?\s+\d+[A-Za-z]*(?:\(\w+\))*", " SECREF ", text, flags=re.I)
    t = re.sub(r"\((?:\d+|[a-z]{1,3})\)", " ", t)
    t = re.sub(r"\b(?:the )?(?:indian penal code|bharatiya nyaya sanhita|code of criminal procedure|"
               r"bharatiya nagarik suraksha sanhita|indian evidence act|bharatiya sakshya adhiniyam|code|sanhita|"
               r"adhiniyam|act)\b(?:\s*,?\s*\d{4})?", " ACTREF ", t, flags=re.I)
    return re.findall(r"[a-z0-9]+", t.lower())


def _terms(text: str, table: dict[str, str]) -> list[str]:
    return sorted(k for k, pat in table.items() if re.search(pat, text, re.I))


def punishment(text: str) -> dict:
    t = text.lower()
    max_terms = sorted({n for m in re.finditer(r"(?:extend|extending) to (?:a term of )?([a-z\- ]+?|\d+) years?", t)
                        if (n := _num(m.group(1).strip())) is not None})
    min_terms = sorted({n for m in re.finditer(r"not be less than ([a-z\- ]+?|\d+) years?", t)
                        if (n := _num(m.group(1).strip())) is not None})
    return {
        "max_years": max_terms, "min_years": min_terms,
        "life_imprisonment": bool(re.search(r"imprisonment for life|imprisonment for the remainder", t)),
        "death": bool(re.search(r"\bdeath\b", t)) and bool(re.search(r"punished with death|with death", t)),
        "fine_mandatory": bool(re.search(r"(?:and|shall)(?: also| shall)? (?:be )?liable to fine|and with fine|and shall also be liable to fine", t)),
        "fine_alternative": bool(re.search(r"or with fine|or fine", t)),
        "rigorous": "rigorous imprisonment" in t, "community_service": "community service" in t,
        "has_punishment": bool(re.search(r"\b(?:punished|punishable|liable to|imprisonment|fine)\b", t)),
    }


def time_limits(text: str) -> list[str]:
    out = []
    for m in re.finditer(r"\b(\d+|[a-z\-]+)\s+(days|hours|months|weeks)\b", text.lower()):
        n = _num(m.group(1))
        if n is not None:
            out.append(f"{n} {m.group(2)}")
    return sorted(set(out))


def features(text: str) -> dict:
    return {
        "mens_rea": _terms(text, MENS_REA_TERMS), "punishment": punishment(text), "time_limits": time_limits(text),
        "evidence_terms": _terms(text, EVIDENCE_TERMS), "procedure_terms": _terms(text, PROCEDURE_TERMS),
        "exceptions": {"explanation": len(re.findall(r"\bExplanation", text)), "illustration": len(re.findall(r"\bIllustrations?", text)),
                       "proviso": len(re.findall(r"\bProvided (?:that|further)", text)),
                       "exception": len(re.findall(r"\bException\b", text))},
    }


def word_diff(old: list[str], new: list[str], limit: int = 40) -> list[dict]:
    sm = difflib.SequenceMatcher(a=old, b=new, autojunk=False)
    ops = []
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag != "equal":
            ops.append({"op": tag, "old": " ".join(old[i1:i2]), "new": " ".join(new[j1:j2])})
    return ops[:limit]


@dataclass
class ChangeReport:
    old_ref: str
    new_ref: str
    classes: list[str]
    legal_review: str = "not_legally_reviewed"
    old_extract: str = ""
    new_extract: str = ""
    differences: list[dict] = field(default_factory=list)
    feature_differences: dict = field(default_factory=dict)
    old_features: dict = field(default_factory=dict)
    new_features: dict = field(default_factory=dict)
    similarity: float | None = None
    legal_impact: list[str] = field(default_factory=list)
    sources: dict = field(default_factory=dict)
    evidence_level: str = "low"
    evidence_reasons: list[str] = field(default_factory=list)
    crosswalk_status: str = ""
    crosswalk_verification: str = ""
    notes: list[str] = field(default_factory=list)

    def as_dict(self) -> dict:
        return asdict(self)


def _extract(provision, ref_sub: str) -> tuple[str, str]:
    """(text, note). Uses the subsection when the reference has one and it parsed; otherwise the whole section."""
    if ref_sub:
        s = provision.subsection(ref_sub)
        if s is not None:
            return s.text, ""
        return provision.text_retrieval, f"subsection {ref_sub} not isolated by the parser: whole section compared"
    return provision.text_retrieval, ""


def compare_texts(old_text: str | None, new_text: str | None, old_ref: str = "", new_ref: str = "",
                  crosswalk_status: str = "", crosswalk_verification: str = "unverified",
                  caveats: list[str] | None = None, sources: dict | None = None) -> ChangeReport:
    r = ChangeReport(old_ref, new_ref, [], crosswalk_status=crosswalk_status,
                     crosswalk_verification=crosswalk_verification, sources=sources or {}, notes=list(caveats or []))
    if crosswalk_status == "no_direct_equivalent":
        r.classes = ["no_direct_equivalent", "not_legally_reviewed"]
        r.evidence_reasons = ["crosswalk draft marks no direct equivalent; absence is itself unverified"]
        return r
    if not old_text or not new_text:
        missing = [n for n, t in (("old", old_text), ("new", new_text)) if not t]
        r.classes = ["insufficient_source_material", "not_legally_reviewed"]
        r.evidence_reasons = [f"{' and '.join(missing)} statutory text not available in the ingested sources"]
        r.old_extract, r.new_extract = (old_text or "")[:1500], (new_text or "")[:1500]
        return r

    r.old_extract, r.new_extract = old_text, new_text
    of, nf = features(old_text), features(new_text)
    r.old_features, r.new_features = of, nf
    on, nn = normalise(old_text), normalise(new_text)
    r.similarity = round(difflib.SequenceMatcher(a=on, b=nn, autojunk=False).ratio(), 3)
    r.differences = word_diff(on, nn)

    diff: dict = {}
    if of["mens_rea"] != nf["mens_rea"]:
        diff["mens_rea"] = {"old": of["mens_rea"], "new": nf["mens_rea"]}
    if of["punishment"] != nf["punishment"]:
        diff["punishment"] = {k: {"old": of["punishment"][k], "new": nf["punishment"][k]}
                              for k in of["punishment"] if of["punishment"][k] != nf["punishment"][k]}
    if of["time_limits"] != nf["time_limits"] or of["procedure_terms"] != nf["procedure_terms"]:
        diff["procedure"] = {"time_limits": {"old": of["time_limits"], "new": nf["time_limits"]},
                             "terms": {"old": of["procedure_terms"], "new": nf["procedure_terms"]}}
    if of["evidence_terms"] != nf["evidence_terms"]:
        diff["evidence"] = {"old": of["evidence_terms"], "new": nf["evidence_terms"]}
    if of["exceptions"] != nf["exceptions"]:
        diff["exceptions_and_explanations"] = {"old": of["exceptions"], "new": nf["exceptions"]}
    r.feature_differences = diff

    classes: list[str] = []
    if on == nn:
        classes.append("no_material_change_identified")
        r.legal_impact.append("Normalised wording is identical (punctuation, numbering and statute names ignored). "
                              "This is a textual finding, not a legal opinion.")
    else:
        if "mens_rea" in diff:
            classes.append("mens_rea_changed")
            r.legal_impact.append(f"The set of mens-rea expressions differs ({diff['mens_rea']['old']} -> "
                                  f"{diff['mens_rea']['new']}). A reviewer must decide whether this alters the required mental state.")
        if "punishment" in diff:
            classes.append("punishment_changed")
            r.legal_impact.append("Extracted punishment elements differ: " + ", ".join(sorted(diff["punishment"])) + ".")
        if "procedure" in diff:
            classes.append("procedural_requirement_changed")
            r.legal_impact.append("Time limits or procedural vocabulary differ.")
        if "evidence" in diff:
            classes.append("evidence_requirement_changed")
            r.legal_impact.append("Evidence-related vocabulary differs (e.g. certificate, expert, electronic record).")
        if "exceptions_and_explanations" in diff:
            r.legal_impact.append("The number of explanations, illustrations, provisos or exceptions differs.")
        if not classes:
            classes.append("partially_changed")
            r.legal_impact.append("Wording differs but none of the extracted features differ. The difference may be "
                                  "drafting only or may be a substantive change the extractor cannot see: legal reading required.")
        elif len(classes) > 1 or r.similarity is not None and r.similarity < 0.6:
            classes.append("partially_changed")
    classes.append("not_legally_reviewed")
    r.classes = classes

    reasons, level = [], "moderate"
    if crosswalk_verification != "human_verified":
        reasons.append("the old->new pairing itself is not human-verified")
        level = "low"
    if caveats:
        reasons += list(caveats)
        level = "low"
    if not reasons:
        reasons.append("both texts present, pairing human-verified; legal interpretation still pending")
        level = "high"
    r.evidence_level, r.evidence_reasons = level, reasons
    return r


def compare_provisions(store, crosswalk_entry, old_ref: tuple[str, str], new_ref: tuple[str, str]) -> ChangeReport:
    """Looks both provisions up in the StatuteStore and compares them. Missing old text -> insufficient_source_material."""
    from enhancement.section_mapper import split_ref
    (oa, oref), (na, nref) = old_ref, new_ref
    osec, osub = split_ref(oref)
    nsec, nsub = split_ref(nref)
    op, np_ = store.find(oa, osec), store.find(na, nsec)
    caveats, sources = [], {}
    old_text = new_text = None
    if op:
        old_text, note = _extract(op, osub)
        caveats += [note] if note else []
        sources["old"] = {"provision": op.id, "source": op.source.model_dump(), "as_on": op.as_on_raw}
        if op.ocr_repairs or op.ocr_suspects:
            caveats.append(f"{op.id}: OCR repairs/suspect tokens present")
    if np_:
        new_text, note = _extract(np_, nsub)
        caveats += [note] if note else []
        sources["new"] = {"provision": np_.id, "source": np_.source.model_dump(), "as_on": np_.as_on_raw}
        if np_.ocr_repairs or np_.ocr_suspects:
            caveats.append(f"{np_.id}: OCR repairs/suspect tokens present")
    status = crosswalk_entry.status if crosswalk_entry else ""
    ver = crosswalk_entry.verification_status if crosswalk_entry else "unverified"
    return compare_texts(old_text, new_text, f"{oa} {oref}", f"{na} {nref}", status, ver, caveats, sources)
