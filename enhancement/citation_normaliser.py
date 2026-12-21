"""Rule-based citation normaliser (no LLM, instant, never wrong about a number).

  "S. 420 IPC" / "sec 420 of the IPC" / "420 IPC" / "u/s 420 Indian Penal Code"
        -> "Section 420 Indian Penal Code"   +   Ref(act="IPC", section="420")

Why: users write the same reference many ways. Normalising it means BM25 sees one clean form,
and the router / mapper get a structured Ref instead of raw text.
"""
import re
from dataclasses import dataclass

from observability.tracing import traced

INDEXED_ACTS = {"BNS", "BNSS", "BSA", "CPA", "ITA", "RTI", "MTA"}   # Acts we have in the index
OLD_ACTS = {"IPC", "CRPC", "IEA"}                                  # replaced laws (mapped to new ones)

ACT_NAMES = {
    "BNS": "Bharatiya Nyaya Sanhita", "BNSS": "Bharatiya Nagarik Suraksha Sanhita",
    "BSA": "Bharatiya Sakshya Adhiniyam", "IPC": "Indian Penal Code",
    "CRPC": "Code of Criminal Procedure", "IEA": "Indian Evidence Act",
    "ITA": "Information Technology Act", "RTI": "Right to Information Act",
    "CPA": "Consumer Protection Act", "MTA": "Model Tenancy Act", "COI": "Constitution of India",
}
ACT_ALIASES = {
    "BNS": ["bns", "bharatiya nyaya sanhita"],
    "BNSS": ["bnss", "bharatiya nagarik suraksha sanhita"],
    "BSA": ["bsa", "bharatiya sakshya adhiniyam"],
    "IPC": ["ipc", "i.p.c", "indian penal code"],
    "CRPC": ["crpc", "cr.p.c", "cr. p. c", "code of criminal procedure"],
    "IEA": ["iea", "indian evidence act", "evidence act"],
    "ITA": ["it act", "i.t. act", "information technology act"],
    "RTI": ["rti act", "rti", "right to information act", "right to information"],
    "CPA": ["consumer protection act", "cpa"],
    "MTA": ["model tenancy act", "mta", "tenancy act"],
    "COI": ["constitution of india", "constitution"],
}

# alias text -> short code, longest alias first so "indian penal code" wins over "penal"
_ALIAS_TO_ACT = {a: act for act, names in ACT_ALIASES.items() for a in names}
_ALIAS_RE = "|".join(
    re.escape(a).replace(r"\ ", r"\s+") for a in sorted(_ALIAS_TO_ACT, key=len, reverse=True)
)
_ACT = rf"(?P<act>{_ALIAS_RE})"
_NUM = r"(?P<num>\d{1,3}[A-Za-z]{0,2})(?:\s*\(\w+\))*(?!\d)"          # 318, 66C, 318(4)
_KEYWORD = r"(?:sections?|secs?\.?|s\.|u/s|articles?|art\.?)"
# a number followed by one of these is a duration or an amount, not a section: "RTI 30 days ago"
_NOT_UNIT = (r"(?![A-Za-z\d])(?!\s*(?:%|(?:days?|weeks?|months?|years?|hours?|din|mahine|saal|rupees|rs|lakh|crore|"
             r"thousand|times|applications?|complaints?|requests?|appeals?)\b))")
_ITEM = r"\d{1,3}[A-Za-z]{0,2}(?:\s*\(\w+\))*" + _NOT_UNIT
_SEP = r"\s*(?:,\s*(?:and\s+)?|&|/|\band\b|\bor\b|\baur\b)\s*"
_ITEMS = rf"(?P<nums>{_ITEM}(?:{_SEP}{_ITEM})+)"

# 1) keyword first:   "section 420 of the IPC", "s. 66C IT Act", "Article 21"
P_KEYWORD = re.compile(rf"\b{_KEYWORD}\s*{_NUM}(?:\s*(?:of|in|under)?\s*(?:the\s+)?{_ACT}\b)?", re.I)
# 2) act first:       "IPC 420", "BNS section 318"
P_ACT_FIRST = re.compile(rf"\b{_ACT}\s*(?:{_KEYWORD}\s*{_NUM}|{_NUM}{_NOT_UNIT})".replace(
    "(?P<num>", "(?P<kwnum>", 1), re.I)
# 3) number then act: "420 IPC"
P_NUM_FIRST = re.compile(rf"(?<![\d.]){_NUM}\s*{_ACT}\b(?!\s+(?:applications?|complaints?|requests?|appeals?)\b)", re.I)
# 4) lists: "sections 316 and 318 of BNS", "IPC 420 and 406"
_ACT2 = _ACT.replace("(?P<act>", "(?P<act2>")
P_LIST_KEYWORD = re.compile(rf"(?:\b{_ACT}\s+)?\b{_KEYWORD}\s*{_ITEMS}(?:\s*(?:of|in|under)?\s*(?:the\s+)?{_ACT2}\b)?", re.I)
P_LIST_ACT_FIRST = re.compile(rf"\b{_ACT}\s*{_ITEMS}", re.I)
P_LIST_ACT_LAST = re.compile(rf"(?<![\d.]){_ITEMS}\s*{_ACT}\b", re.I)


@dataclass
class Ref:
    act: str | None        # "IPC", "BNS", ... or None when the user did not say
    section: str           # "420", "66C"
    raw: str               # the text as typed

    @property
    def key(self) -> str:
        return f"{self.act or '?'}-{self.section}"


@dataclass
class NormalisedQuery:
    text: str              # question with references rewritten in canonical form
    refs: list[Ref]


def _canonical(act: str | None, num: str) -> str:
    if act == "COI":
        return f"Article {num} of the Constitution of India"
    return f"Section {num} {ACT_NAMES[act]}" if act else f"Section {num}"


def _act_code(raw_act: str | None) -> str | None:
    if not raw_act:
        return None
    return _ALIAS_TO_ACT.get(re.sub(r"\s+", " ", raw_act.lower()).strip())


_ANY_ACT = re.compile(rf"\b{_ACT}\b", re.I)


@traced("citation_normaliser")
def normalise_citations(question: str) -> NormalisedQuery:
    # 1) collect matches from all patterns; one match can hold several references (a list)
    found = []
    for pattern in (P_LIST_KEYWORD, P_LIST_ACT_FIRST, P_LIST_ACT_LAST, P_KEYWORD, P_ACT_FIRST, P_NUM_FIRST):
        for m in pattern.finditer(question):
            parts = m.groupdict()
            act = _act_code(parts.get("act") or parts.get("act2"))
            if parts.get("nums"):
                numbers = re.findall(r"\d{1,3}[A-Za-z]{0,2}", re.sub(r"\(\w+\)", "", parts["nums"]))
            else:
                numbers = [parts.get("num") or parts.get("kwnum")]
            if act is None and m.group(0).lower().startswith("art"):        # "Article 21" -> Constitution
                act = "COI"
            found.append((m.start(), m.end(), [Ref(act, x.upper(), m.group(0)) for x in numbers]))

    # 2) when matches overlap keep the longest one ("IPC section 498A" beats "section 498A")
    spans: list[tuple[int, int, list[Ref]]] = []
    for start, end, group in sorted(found, key=lambda x: (x[0], -(x[1] - x[0]))):
        if not any(start < e and s < end for s, e, _ in spans):
            spans.append((start, end, group))
    spans.sort(key=lambda x: x[0])

    # 3) "What does the RTI Act say about section 6?" -> the Act is named elsewhere in the sentence
    mentioned = {_act_code(m.group("act")) for m in _ANY_ACT.finditer(question)} - {None}
    if len(mentioned) == 1:
        only = next(iter(mentioned))
        for _, _, group in spans:
            for ref in group:
                ref.act = ref.act or only

    # 4) rebuild the sentence with canonical references
    out, last, refs = [], 0, []
    for start, end, group in spans:
        out.append(question[last:start])
        out.append(" and ".join(_canonical(r.act, r.section) for r in group))
        last = end
        for ref in group:
            if all(ref.key != r.key for r in refs):
                refs.append(ref)
    out.append(question[last:])
    return NormalisedQuery("".join(out), refs)
