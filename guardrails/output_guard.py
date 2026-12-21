"""Output guardrail: runs AFTER the LLM. Its job is to make a made-up citation impossible to ship.

 1. every [ID] in the answer must be a section we actually retrieved - others are removed
 2. no valid citation left -> the answer is replaced by a safe "could not find" message
 3. a section number in the text that we never retrieved -> flagged (counted in metrics)
 4. the disclaimer is always present
"""
import re
from dataclasses import dataclass, field

SECTION_ID = re.compile(r"\b[A-Z]{2,8}-\d{1,3}[A-Z]{0,2}\b")
# any bracket that holds at least one section id: "[BNS-318]", "[BNS-318, BNS-316]", "[BNS-318(4)]"
CITE_GROUP = re.compile(r"\[[^\[\]]*\b[A-Z]{2,8}-\d{1,3}[A-Z]{0,2}\b[^\[\]]*\]")
SECTION_MENTION = re.compile(r"\b(?:Section|Sections|Sec\.|धारा|dhara)\s+(\d{1,3}[A-Z]{0,2})\b", re.I)

DISCLAIMER = {
    "en": "This is general information, not legal advice.",
    "hinglish": "Ye sirf general jaankari hai, legal advice nahi hai.",
    "hi": "यह केवल सामान्य जानकारी है, कानूनी सलाह नहीं है।",
}
NOT_FOUND = {
    "en": "I could not find a section in my indexed Acts that answers this. Please rephrase, or ask a lawyer.",
    "hinglish": "Mere indexed Acts mein is sawaal ka jawab nahi mila. Kripya sawaal alag tarah se poochiye ya kisi vakeel se milein.",
    "hi": "मेरे सूचीबद्ध अधिनियमों में इसका उत्तर नहीं मिला। कृपया प्रश्न दोबारा पूछें या किसी वकील से मिलें।",
}


@dataclass
class GuardedAnswer:
    answer: str
    cited_ids: list[str] = field(default_factory=list)      # valid citations, in order of first use
    flags: list[str] = field(default_factory=list)


def apply_output_guard(answer: str, allowed_ids: set[str], language: str = "en",
                       extra_numbers: set[str] | None = None) -> GuardedAnswer:
    lang = language if language in DISCLAIMER else "en"
    flags: list[str] = []

    groups = CITE_GROUP.findall(answer)
    cited = list(dict.fromkeys(i for group in groups for i in SECTION_ID.findall(group)))   # unique, keeps order
    invalid = [c for c in cited if c not in allowed_ids]

    def keep_allowed(match: re.Match) -> str:                          # rewrite as one "[ID]" per valid id
        return " ".join(f"[{i}]" for i in SECTION_ID.findall(match.group(0)) if i in allowed_ids)

    answer = CITE_GROUP.sub(keep_allowed, answer)
    if invalid:
        answer = re.sub(r"[ \t]+([.,;:])", r"\1", answer)              # no " ." left behind
        flags.append("invalid_citation_removed")
    valid = [c for c in cited if c in allowed_ids]

    if not valid:
        flags.append("no_citation")
        answer = NOT_FOUND[lang]
    else:
        allowed_numbers = {i.split("-", 1)[1] for i in allowed_ids} | (extra_numbers or set())
        mentioned = {m.upper() for m in SECTION_MENTION.findall(answer)}
        if mentioned - {n.upper() for n in allowed_numbers}:
            flags.append("ungrounded_section_mention")

    answer = re.sub(r"[ \t]+\n", "\n", answer).strip()
    if DISCLAIMER[lang] not in answer:
        answer += f"\n\n{DISCLAIMER[lang]}"
    return GuardedAnswer(answer, valid, flags)
