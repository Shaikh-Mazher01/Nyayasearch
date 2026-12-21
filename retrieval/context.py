"""Turns one section into the text block the answer model reads (and RAGAS judges).

Why this exists: a long section (BNS-318 "Cheating" is ~3,700 characters) keeps its punishment in the LAST
sub-sections. Cutting at a fixed length silently dropped the penalty from the prompt. `fit_text` keeps the opening
sub-section and every sub-section that talks about punishment, and drops the least useful middle text instead.
"""
import re

# split before "(2) ", "(3) " ... but only after a sentence end, so "sub-section (1) of" is not split
_SUBSECTION = re.compile(r"(?<=[.;:])\s+(?=\(\d{1,2}\)\s)")
_KEY = re.compile(r"punish|imprison|\bfine\b|liable|penalt|death", re.I)
_GAP = " […] "


def _cut(text: str, limit: int) -> str:
    """Cut at a sentence end when possible."""
    if len(text) <= limit:
        return text
    head = text[:limit]
    end = max(head.rfind(". "), head.rfind("; "))
    return head[: end + 1] if end > limit * 0.5 else head


def fit_text(text: str, max_chars: int) -> str:
    """Shorten `text` to about `max_chars`, keeping the opening and the punishment sub-sections."""
    if len(text) <= max_chars:
        return text
    parts = [p for p in _SUBSECTION.split(text) if p.strip()]
    if len(parts) < 2:
        return _cut(text, max_chars)

    key_idx = [i for i in range(1, len(parts)) if _KEY.search(parts[i])]
    key_total = sum(len(parts[i]) for i in key_idx)
    head_budget = max(max_chars - key_total, max_chars // 2)
    head = _cut(parts[0], head_budget)
    chosen = {0: head + (_GAP.rstrip() if len(head) < len(parts[0]) else "")}      # mark text cut from the opening part
    used = len(chosen[0])

    for i in key_idx + [i for i in range(1, len(parts)) if i not in key_idx]:   # punishment first, then the rest
        room = max_chars - used
        if len(parts[i]) <= room:
            chosen[i] = parts[i]
            used += len(parts[i]) + 1
        elif i in key_idx and room > 200:                                       # a long punishment clause: keep its start
            chosen[i] = _cut(parts[i], room)
            used += len(chosen[i]) + 1

    out, previous = [], -1
    for i in sorted(chosen):
        if previous != -1 and i != previous + 1:
            out.append(_GAP.strip())
        out.append(chosen[i])
        previous = i
    if previous != len(parts) - 1:
        out.append(_GAP.strip())
    return " ".join(out)


def context_block(section, max_chars: int) -> str:
    """The exact block the answer model sees for one section."""
    return (f"[{section.id}] {section.label()} - {section.title} (as on {section.as_on or 'n/a'})\n"
            f"{fit_text(section.text, max_chars)}")
