"""Splits one section's text into subsections and clauses without rewriting a single character of wording.

Markers are accepted only in sequence ((1), (2), (3)...) and only after a sentence boundary, so a cross-reference
such as "sub-section (2) of section 5" is not mistaken for a subsection. Anything that cannot be split safely
stays whole in `preamble`; the parser never guesses."""
import re

from legal.models import Clause, Subsection

_HEAD = re.compile(r"^\s*\d+[A-Za-z]{0,3}\.\s*[^—–]{0,300}?\.?\s*[—–-]{1,2}\s*", re.S)


def strip_heading(text: str) -> str:
    m = _HEAD.match(text)
    return text[m.end():] if m else text


def _split_sequential(body: str, labels: list[str]) -> list[tuple[str, str]]:
    """Find labels in order; return [(label, text)] and the leading remainder as label ''."""
    pos, spans = 0, []
    for lab in labels:
        pat = re.compile(r"(?:^|(?<=[.;:—–\-\]\)])\s)\s*" + re.escape(lab) + r"\s", re.M)
        m = pat.search(body, pos)
        if not m:
            break
        spans.append((lab, m.start(), m.end()))
        pos = m.end()
    if not spans:
        return [("", body)]
    out = [("", body[:spans[0][1]].strip())]
    for i, (lab, _, end) in enumerate(spans):
        stop = spans[i + 1][1] if i + 1 < len(spans) else len(body)
        out.append((lab, body[end:stop].strip()))
    return out


def _clauses(text: str) -> tuple[str, list[Clause]]:
    letters = [f"({c})" for c in "abcdefghijklmnopqrstuvwxyz"]
    parts = _split_sequential(text, letters)
    if len(parts) < 3:                       # a single "(a)" is not a list
        return text, []
    return parts[0][1], [Clause(label=l, text=t) for l, t in parts[1:]]


def parse_subsections(section_text: str) -> tuple[str, list[Subsection]]:
    """Returns (preamble, subsections). Subsection text keeps its clauses inline AND as structured clauses."""
    body = strip_heading(section_text)
    nums = [f"({i})" for i in range(1, 40)]
    parts = _split_sequential(body, nums)
    preamble, subs = parts[0][1], []
    for lab, txt in parts[1:]:
        lead, clauses = _clauses(txt)
        subs.append(Subsection(label=lab, text=txt, clauses=clauses))
    return preamble, subs
