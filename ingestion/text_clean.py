"""Removes stray capital letters that the PDF text layer injects into words ("extIortion", "mCay", "thCe").

Rule (deliberately conservative): a word that starts lowercase and has capitals inside is repaired only when the
word WITHOUT those capitals already appears, clean, somewhere else in the corpus. Anything else is left alone,
so real text is never rewritten by guesswork.
"""
import re
from collections import Counter

_TOKEN = re.compile(r"[A-Za-z]+")
_STRAY = re.compile(r"\b[a-z]+[A-Z][A-Za-z]*\b")


def build_vocab(texts, min_count: int = 2) -> set[str]:
    """Words that occur at least `min_count` times written in plain lowercase."""
    counts: Counter = Counter()
    for text in texts:
        counts.update(w for w in _TOKEN.findall(text) if w.islower())
    return {w for w, c in counts.items() if c >= min_count}


def clean_text(text: str, vocab: set[str]) -> tuple[str, int]:
    """Returns (cleaned text, number of words repaired)."""
    fixed = 0

    def repair(match: re.Match) -> str:
        nonlocal fixed
        word = match.group(0)
        candidate = re.sub(r"[A-Z]", "", word)
        if len(candidate) >= 2 and candidate in vocab:
            fixed += 1
            return candidate
        return word

    return _STRAY.sub(repair, text), fixed


def clean_sections(sections: list) -> int:
    """Repairs `text` and `title` of Section objects in place. Returns how many words were repaired."""
    vocab = build_vocab(s.text for s in sections)
    total = 0
    for s in sections:
        s.text, n1 = clean_text(s.text, vocab)
        s.title, n2 = clean_text(s.title, vocab)
        total += n1 + n2
    return total
