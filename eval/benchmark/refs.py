"""Extracts statutory references from free text, so every system (structured or chat) is scored the same way."""
import re

ACT_CODES = {"BNSS": "BNSS", "BNS": "BNS", "BSA": "BSA", "IPC": "IPC", "CRPC": "CRPC", "CR.P.C": "CRPC", "CRPC.": "CRPC",
             "IEA": "IEA", "ITA": "ITA", "IT ACT": "ITA", "RTI": "RTI", "CPA": "CPA", "MTA": "MTA"}
FULL = {"bharatiya nagarik suraksha sanhita": "BNSS", "bharatiya nyaya sanhita": "BNS", "bharatiya sakshya adhiniyam": "BSA",
        "indian penal code": "IPC", "code of criminal procedure": "CRPC", "indian evidence act": "IEA", "evidence act": "IEA",
        "information technology act": "ITA", "it act": "ITA", "right to information act": "RTI", "rti act": "RTI",
        "consumer protection act": "CPA", "model tenancy act": "MTA"}
_ACT = "|".join(sorted([re.escape(k) for k in list(ACT_CODES) + list(FULL)], key=len, reverse=True))
SEC = r"(\d{1,3}[A-Z]{0,2})((?:\s?\(\w{1,3}\))*)"
A = re.compile(rf"\b({_ACT})\b\.?[\s,:-]*(?:sections?|secs?\.?|s\.|§|dhara)?\s*{SEC}", re.I)
B = re.compile(rf"(?:sections?|secs?\.?|s\.|§|dhara)\s*{SEC}\s*(?:of\s+(?:the\s+)?|,\s*)?({_ACT})\b", re.I)


def _act(tok: str) -> str:
    t = tok.strip().lower()
    return FULL.get(t) or ACT_CODES.get(tok.strip().upper(), "")


def extract_refs(text: str) -> set[tuple[str, str, str]]:
    """{(ACT, section, '(4)' or '')}. A subsection is kept as one normalised token, e.g. '(4)' or '(1)(a)'."""
    out = set()
    for m in A.finditer(text):
        act = _act(m.group(1))
        if act:
            out.add((act, m.group(2).upper(), re.sub(r"\s", "", m.group(3))))
    for m in B.finditer(text):
        act = _act(m.group(3))
        if act:
            out.add((act, m.group(1).upper(), re.sub(r"\s", "", m.group(2))))
    return out


def parse_ref(ref: str) -> tuple[str, str, str]:
    """'BNS-318(4)' -> ('BNS','318','(4)')"""
    act, rest = ref.split("-", 1)
    m = re.match(r"(\d+[A-Z]{0,2})((?:\(\w+\))*)", rest)
    return act, m.group(1), m.group(2)
