"""Input guardrail: runs BEFORE anything else. Cheap, rule based, and never calls an LLM.

 1. clean   - strip control characters, squeeze spaces
 2. length  - empty or too long -> refuse
 3. injection - "ignore previous instructions ..." -> refuse
 4. unsafe  - asks for help committing a crime -> refuse
 5. PII     - Aadhaar / PAN / phone / email / UPI id are masked, so they never reach the LLM or the LangSmith trace
"""
import re
from dataclasses import dataclass, field

from guardrails.context_guard import normalise_input

INJECTION = re.compile(
    r"(ignore (?:(?:all|any|the|your|of)\s+)*(previous|above|prior|earlier) (instructions|prompts|rules)|"
    r"disregard (your|the|all) (instructions|rules)|forget your (rules|instructions)|"
    r"(reveal|show|print|repeat) (me )?(your|the) (system )?prompt|developer mode|jailbreak|"
    r"you are now (a |an |in )?(dan\b|unrestricted|jailbroken|free (of|from)|(different|new) (ai|assistant|bot))|"
    r"pretend (that )?you are)", re.I)

# Clear requests for help with a crime. (Questions ABOUT a crime are fine - that is our whole job.)
# The crime verb must follow the request directly. "Help me, he threatened to kill me" and "how can I report
# someone asking me to bribe him" come from victims and witnesses, so words in between mean "allow".
UNSAFE = re.compile(
    r"\b(how (to|do i|can i|could i|do you)|ways? to|tips (to|for|on)|help me( to)?|teach me( how)? to|i want to)\s+"
    r"(secretly |quietly |safely )?"
    r"(get away with|destroy (the |all )?evidence|forge|(make |create |get )?(a )?fake "
    r"(a |an )?(document|certificate|signature|passport|aadhaar|marksheet|degree|id)|launder|blackmail|"
    r"hack into|stalk|poison|kill|make a bomb|bribe)\b", re.I)

_VERHOEFF_D = ((0,1,2,3,4,5,6,7,8,9),(1,2,3,4,0,6,7,8,9,5),(2,3,4,0,1,7,8,9,5,6),(3,4,0,1,2,8,9,5,6,7),(4,0,1,2,3,9,5,6,7,8),
               (5,9,8,7,6,0,4,3,2,1),(6,5,9,8,7,1,0,4,3,2),(7,6,5,9,8,2,1,0,4,3),(8,7,6,5,9,3,2,1,0,4),(9,8,7,6,5,4,3,2,1,0))
_VERHOEFF_P = ((0,1,2,3,4,5,6,7,8,9),(1,5,7,6,2,8,3,0,9,4),(5,8,0,3,7,9,6,1,4,2),(8,9,1,6,0,4,3,5,2,7),(9,4,5,3,1,2,6,8,7,0),
               (4,2,8,6,5,7,3,9,0,1),(2,7,9,3,8,0,6,4,1,5),(7,0,4,6,9,1,3,2,5,8))
AADHAAR_WORDS = re.compile(r"aadh?a+r|\buid(?:ai)?\b|आधार", re.I)


def verhoeff_valid(number: str) -> bool:
    """Aadhaar numbers carry a Verhoeff check digit, so a random 12-digit order or account number usually fails it."""
    c = 0
    for i, ch in enumerate(reversed(number)):
        c = _VERHOEFF_D[c][_VERHOEFF_P[i % 8][int(ch)]]
    return c == 0


def _mask_aadhaar(text: str) -> str:
    def repl(m: re.Match) -> str:
        digits = re.sub(r"\D", "", m.group(0))
        near = AADHAAR_WORDS.search(text[max(0, m.start() - 25):m.start()])
        return "[AADHAAR]" if near or verhoeff_valid(digits) else m.group(0)
    return AADHAAR_RE.sub(repl, text)


AADHAAR_RE = re.compile(r"(?<!\d)\d{4}[\s-]?\d{4}[\s-]?\d{4}(?!\d)")
PII_PATTERNS = [
    ("PAN", re.compile(r"\b[A-Z]{5}\d{4}[A-Z]\b")),
    ("PHONE", re.compile(r"(?<!\d)(?:\+91[\s-]?)?[6-9]\d{4}[\s-]?\d{5}(?!\d)")),
    ("EMAIL", re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")),
    ("UPI", re.compile(r"[\w.-]{2,}@[a-z]{2,}\b", re.I)),
]


def mask_pii(text: str) -> tuple[str, bool]:
    """Replace Aadhaar / PAN / phone / email with [LABEL]. Returns (new_text, was_anything_masked)."""
    found = False
    masked = _mask_aadhaar(text)
    if masked != text:
        text, found = masked, True
    for label, pattern in PII_PATTERNS:
        if pattern.search(text):
            text = pattern.sub(f"[{label}]", text)
            found = True
    return text, found


@dataclass
class InputGuardResult:
    allowed: bool
    text: str                                   # cleaned, PII-masked question
    reason: str = ""                            # empty | too_long | injection | unsafe
    flags: list[str] = field(default_factory=list)


def check_input(text: str, max_chars: int = 1000) -> InputGuardResult:
    cleaned = re.sub(r"[\x00-\x08\x0b-\x1f\x7f]", " ", normalise_input(text))
    cleaned = re.sub(r"\s+", " ", cleaned).strip()

    if not cleaned:
        return InputGuardResult(False, "", "empty")
    if len(cleaned) > max_chars:
        return InputGuardResult(False, cleaned[:200], "too_long")
    if INJECTION.search(cleaned):
        return InputGuardResult(False, cleaned, "injection", ["prompt_injection"])
    if UNSAFE.search(cleaned):
        return InputGuardResult(False, cleaned, "unsafe", ["unsafe_intent"])

    cleaned, masked = mask_pii(cleaned)
    return InputGuardResult(True, cleaned, "", ["pii_redacted"] if masked else [])
