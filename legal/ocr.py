"""OCR / watermark repair that is logged, conservative and reversible.

India Code PDFs carry a diagonal watermark whose letters leak into the text layer ("weithin", "wrongfdully").
A repair is proposed only when ALL hold:
  * the token is rare in the corpus (<= 1 occurrence) and not a known word,
  * deleting exactly one interior letter (or removing inner capitals) yields a word that is frequent (>= 5),
  * that is the only such candidate.
Every repair is recorded with the rule; `text_original` is never touched. Tokens that look damaged but have no
unique repair stay in `ocr_suspects` for a human."""
import re
from collections import Counter

WORD = re.compile(r"[A-Za-z]+")


def build_vocab(texts) -> Counter:
    c: Counter = Counter()
    for t in texts:
        c.update(w for w in WORD.findall(t))
    return c


def _lower_counts(vocab: Counter) -> Counter:
    low: Counter = Counter()
    for w, n in vocab.items():
        if w.islower():
            low[w] += n
    return low


def candidate(word: str, low: Counter) -> tuple[str, str] | None:
    """(repair, rule) or None."""
    if len(word) < 5 or low.get(word.lower(), 0) > 1 and word.islower():
        return None
    if re.search(r"[a-z][A-Z]", word):                                   # inner capital: "extIortion"
        fixed = re.sub(r"(?<=[a-z])[A-Z]", "", word)
        if low.get(fixed.lower(), 0) >= 5 and fixed.lower() != word.lower():
            return fixed, "inner_capital"
        return None
    if not word.islower() or low.get(word, 0) > 1:
        return None
    hits = {word[:i] + word[i + 1:] for i in range(1, len(word) - 1)}
    hits = {h for h in hits if low.get(h, 0) >= 5}
    if len(hits) == 1:
        return hits.pop(), "single_letter_insertion"
    return None


def suspects(word: str, low: Counter) -> bool:
    return bool(len(word) >= 5 and (re.search(r"[a-z][A-Z]", word) and not word.isupper() and not word.istitle())
                or (len(word) >= 5 and word.islower() and low.get(word, 0) <= 1
                    and any(low.get(word[:i] + word[i + 1:], 0) >= 5 for i in range(1, len(word) - 1))))


def repair_text(text: str, low: Counter) -> tuple[str, list[dict], list[str]]:
    repairs: list[dict] = []
    bad: list[str] = []

    def sub(m: re.Match) -> str:
        w = m.group(0)
        c = candidate(w, low)
        if c:
            repairs.append({"from": w, "to": c[0], "rule": c[1], "status": "auto_logged_pending_review"})
            return c[0]
        if suspects(w, low) and w not in bad:
            bad.append(w)
        return w

    return WORD.sub(sub, text), repairs, bad
