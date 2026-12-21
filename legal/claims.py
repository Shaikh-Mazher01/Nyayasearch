"""Claim-level citation validation (replaces "was this ID retrieved?" as the only test).

For every substantive sentence of an answer:
  1. find the cited passages ([BNS-318], [BNS-318(4)] narrows to subsection 4 when it can be isolated)
  2. check that numbers and units (7 years, 24 hours, Rs 5,000) appear in the cited text
  3. check that the key legal vocabulary (death, life, fine, rigorous, dishonestly ...) in the claim appears there
  4. check lexical coverage of the claim's content words by the passage
  5. assertions that something "changed" / "did not change" (mens rea, ingredients, punishment) need an explicit
     change fact; the passage alone can never support them
Unsupported claims are removed, partly supported ones are qualified, and if nothing supported remains the answer is
replaced by an abstention. This is a deterministic *support check*, not a proof of legal correctness."""
import re
from dataclasses import asdict, dataclass, field
from typing import Callable

from guardrails.output_guard import DISCLAIMER, NOT_FOUND
from legal.compare import _num

CITE = re.compile(r"\[([A-Z]{2,8}-\d{1,3}[A-Z]{0,2})((?:\(\w+\))*)\]")
STOP = set("""this that with from have been were will shall which their there than then them they also into such these those
under over what when where while would could should about after before other only more most some many each both does
done being make made your you are can may not any the and for its has had was but all per via given within without
section sections act sanhita adhiniyam provides provide states state says said says law laws person persons whoever
according means mean called term terms covers cover applies apply general information advice legal""".split())
KEY_VOCAB = ["death", "life", "imprisonment", "fine", "rigorous", "simple", "warrant", "arrest", "certificate", "expert",
             "bail", "cognizable", "non-cognizable", "magistrate", "dishonestly", "fraudulently", "intentionally",
             "knowingly", "forgery", "cheating", "murder", "theft", "burden", "presume", "admissible"]
CHANGE_ASSERT = re.compile(
    r"\b(unchanged|not changed|no change|has not changed|did not change|same as|remains? the same|identical|"
    r"changed|has changed|now requires?|no longer|increased|reduced|enhanced|replaced|added|dropped|removed)\b", re.I)
CHANGE_TOPIC = {"mens_rea": r"mens rea|intention|knowledge|dishonest|fraudulent|mental", "ingredients": r"ingredient|elements?",
                "punishment": r"punishment|penalty|imprisonment|sentence|fine\b"}
NOT_CLAIM = re.compile(r"(could not find|cannot|can't|do not know|not available|not in (?:the|our)|no entry|not reviewed|"
                       r"consult|speak to a lawyer|general information|not legal advice|insufficient|unable to)", re.I)
UNITS = {"year": "year", "years": "year", "month": "month", "months": "month", "day": "day", "days": "day",
         "hour": "hour", "hours": "hour", "week": "week", "weeks": "week"}


def stem(w: str) -> str:
    for suf in ("ingly", "ing", "edly", "ed", "ly", "es", "s"):
        if w.endswith(suf) and len(w) - len(suf) >= 4:
            return w[: -len(suf)]
    return w


def content_words(text: str) -> set[str]:
    return {stem(w) for w in re.findall(r"[a-z][a-z\-]{3,}", text.lower()) if w not in STOP}


def quantities(text: str) -> set[tuple[int, str]]:
    out = set()
    t = text.lower().replace(",", "")
    for m in re.finditer(r"(\d+|[a-z]+(?:[- ][a-z]+)?)\s+(years?|months?|days?|hours?|weeks?)\b", t):
        n = _num(m.group(1))
        if n is None and " " in m.group(1):            # "up to seven" -> take the last word
            n = _num(m.group(1).split()[-1])
        if n is not None:
            out.add((n, UNITS[m.group(2)]))
    for m in re.finditer(r"(?:rs\.?|₹|rupees)\s*(\d+)", t):
        out.add((int(m.group(1)), "rupee"))
    return out


@dataclass
class ClaimResult:
    text: str
    status: str                     # supported | partially_supported | unsupported | uncited | not_a_claim
    cited_ids: list[str] = field(default_factory=list)
    evidence_id: str = ""
    evidence_extract: str = ""
    coverage: float = 0.0
    reasons: list[str] = field(default_factory=list)


@dataclass
class ValidationReport:
    answer: str
    claims: list[ClaimResult]
    flags: list[str]
    abstained: bool = False

    @property
    def substantive(self) -> list[ClaimResult]:
        return [c for c in self.claims if c.status != "not_a_claim"]

    def rates(self) -> dict:
        n = len(self.substantive) or 1
        cnt = lambda s: sum(c.status == s for c in self.substantive)
        return {"claims": len(self.substantive), "supported": cnt("supported"),
                "partially_supported": cnt("partially_supported"), "unsupported": cnt("unsupported"),
                "uncited": cnt("uncited"), "claim_support_rate": round(cnt("supported") / n, 3),
                "unsupported_claim_rate": round((cnt("unsupported") + cnt("uncited")) / n, 3)}

    def as_dict(self) -> dict:
        return {"rates": self.rates(), "flags": self.flags, "abstained": self.abstained,
                "claims": [asdict(c) for c in self.claims]}


def split_sentences(answer: str) -> list[str]:
    out = []
    for block in re.split(r"\n+", answer):
        block = block.strip(" -*•\t")
        if block:
            out += [s.strip() for s in re.split(r"(?<=[.!?])\s+(?=[A-Z\[\u0900-\u097F])", block) if s.strip()]
    return out


def _best_extract(claim_words: set[str], passage: str, width: int = 260) -> tuple[str, float]:
    best, score = passage[:width], 0.0
    sents = re.split(r"(?<=[.;:])\s+", passage)
    for i in range(len(sents)):
        window = " ".join(sents[i:i + 2])
        s = len(claim_words & content_words(window)) / (len(claim_words) or 1)
        if s > score:
            best, score = window, s
    return (best[:width] + ("…" if len(best) > width else "")), score


def validate_claim(sentence: str, passages: dict[str, str], *, subsection: Callable[[str, str], str | None] | None = None,
                   notes: str = "", change_facts: dict | None = None, last_ids: list[str] | None = None,
                   thresholds: tuple[float, float] = (0.5, 0.3)) -> ClaimResult:
    ids_sub = [(m.group(1), m.group(2)) for m in CITE.finditer(sentence)]
    cited = list(dict.fromkeys(i for i, _ in ids_sub))
    bare = CITE.sub(" ", sentence)
    words = content_words(bare)
    quant = quantities(bare)
    topical_change = bool(CHANGE_ASSERT.search(bare)) and any(re.search(p, bare, re.I) for p in CHANGE_TOPIC.values())
    short = len(words) < 3 and not quant and not cited
    if not topical_change and (short or bare.strip().endswith("?") or NOT_CLAIM.search(bare)):
        return ClaimResult(sentence, "not_a_claim", cited)
    if not cited and last_ids:
        return ClaimResult(sentence, "uncited", [], reasons=["no citation on this sentence"])
    if not cited:
        return ClaimResult(sentence, "uncited", [], reasons=["no citation on this sentence"])

    reasons: list[str] = []
    pieces: list[tuple[str, str]] = []
    for cid, subs in ids_sub:
        text = passages.get(cid)
        if text is None:
            reasons.append(f"{cid} not among the retrieved passages")
            continue
        if subs and subsection:
            narrowed = subsection(cid, subs.split(")")[0] + ")")
            if narrowed:
                pieces.append((f"{cid}{subs.split(')')[0]})", narrowed))
                continue
            reasons.append(f"subsection {subs} of {cid} could not be isolated; whole section used")
        pieces.append((cid, text))
    if not pieces:
        return ClaimResult(sentence, "unsupported", cited, reasons=reasons or ["no usable passage"])

    support_text = " ".join(t for _, t in pieces)
    # change assertions need a change fact
    if CHANGE_ASSERT.search(bare):
        topics = [k for k, pat in CHANGE_TOPIC.items() if re.search(pat, bare, re.I)]
        asserting_change = bool(topics) and bool(re.search(r"change|unchanged|same|identical|no longer|increase|reduc|enhanc", bare, re.I))
        if asserting_change:
            facts = change_facts or {}
            missing = [t for t in topics if facts.get(t) is None]
            if missing:
                return ClaimResult(sentence, "unsupported", cited, reasons=reasons + [
                    f"asserts a change/no-change for {missing} but no reviewed change fact exists (null = not reviewed)"])
            basis = "reviewed change fact" if facts.get("verified") else "unverified change fact (secondary source)"
            fact_note = f"basis: {basis}; the passage itself cannot support a change statement"
            return ClaimResult(sentence, "supported" if facts.get("verified") else "partially_supported", cited,
                               pieces[0][0], pieces[0][1][:200], 1.0, reasons + [fact_note])

    claim_q = quant
    missing_q = sorted(q for q in claim_q if q not in quantities(support_text + " " + notes))
    if missing_q:
        return ClaimResult(sentence, "unsupported", cited, pieces[0][0], pieces[0][1][:200], 0.0, reasons + [
            "quantity not found in cited text: " + ", ".join(f"{n} {u}" for n, u in missing_q)])

    lowered_support = (support_text + " " + notes).lower()
    missing_v = [v for v in KEY_VOCAB if re.search(rf"\b{re.escape(v)}", bare.lower()) and stem(v) not in lowered_support]
    if missing_v:
        return ClaimResult(sentence, "unsupported", cited, pieces[0][0], pieces[0][1][:200], 0.0, reasons + [
            "legal term(s) not in cited text: " + ", ".join(missing_v)])

    support_words = content_words(support_text) | content_words(notes)
    coverage = len(words & support_words) / (len(words) or 1)
    best_id, best_text = max(pieces, key=lambda p: len(words & content_words(p[1])))
    extract, _ = _best_extract(words, best_text)
    hi, lo = thresholds
    status = "supported" if coverage >= hi else "partially_supported" if coverage >= lo else "unsupported"
    if status != "supported":
        reasons.append(f"only {coverage:.0%} of the claim's key words appear in the cited text")
    return ClaimResult(sentence, status, cited, best_id, extract, round(coverage, 3), reasons)


def validate_answer(answer: str, passages: dict[str, str], *, subsection=None, notes: str = "",
                    change_facts: dict | None = None, language: str = "en") -> ValidationReport:
    disclaimers = set(DISCLAIMER.values())
    results, kept, flags, last_ids = [], [], [], []
    for sent in split_sentences(answer):
        if sent in disclaimers:
            kept.append(sent)
            continue
        r = validate_claim(sent, passages, subsection=subsection, notes=notes, change_facts=change_facts, last_ids=last_ids)
        results.append(r)
        if r.cited_ids:
            last_ids = r.cited_ids
        if r.status in ("supported", "not_a_claim"):
            kept.append(sent)
        elif r.status == "partially_supported":
            kept.append(sent.rstrip() + " (only partly supported by the cited text; please check the section)")
            flags.append("claim_partially_supported")
        else:
            flags.append("claim_removed_" + r.status)
    rep = ValidationReport("\n".join(kept), results, sorted(set(flags)))
    if not any(c.status in ("supported", "partially_supported") for c in results):
        lang = language if language in NOT_FOUND else "en"
        rep.answer = NOT_FOUND[lang] + "\n\n" + DISCLAIMER[lang]
        rep.abstained = True
        rep.flags = sorted(set(rep.flags) | {"abstained_unsupported"})
    elif not rep.answer.strip().endswith(tuple(disclaimers)):
        lang = language if language in DISCLAIMER else "en"
        rep.answer += "\n\n" + DISCLAIMER[lang]
    return rep


def should_abstain(top_rerank_score: float | None, n_context: int, floor: float = -6.0) -> bool:
    """Retrieval-level abstention: no context, or the best re-ranker score is far below the 'relevant' region."""
    return n_context == 0 or (top_rerank_score is not None and top_rerank_score < floor)
