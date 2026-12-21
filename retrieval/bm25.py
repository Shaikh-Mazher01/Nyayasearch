"""Sparse (keyword) retrieval with BM25.

Why we need it: section numbers, act names and Latin terms are exact tokens.
"Section 318" must find section 318 - embeddings alone are bad at that.
"""
import re

from rank_bm25 import BM25Okapi

from ingestion.models import Section
from observability.tracing import traced
from retrieval.filters import SearchFilters
from retrieval.types import Hit


def stem(word: str) -> str:
    """Tiny suffix stripper so 'cheated', 'cheating', 'cheats' all become 'cheat'.
    Not linguistically perfect - it only has to be the SAME for the index and for the query."""
    if word.isdigit():
        return word
    for suffix in ("ing", "ed", "es", "s"):
        if word.endswith(suffix) and len(word) - len(suffix) >= 4:
            return word[: -len(suffix)]
    return word


def tokenize(text: str) -> list[str]:
    """Lowercase words and numbers, lightly stemmed. Numbers are kept: '318' IS the answer."""
    return [stem(w) for w in re.findall(r"\w+", text.lower())]


class BM25Index:
    def __init__(self, sections: list[Section]):
        self.sections = sections
        # We add act name + section number + title in front, so "BNS 318 cheating" matches strongly.
        docs = [tokenize(f"{s.short} {s.act_name} section {s.section_no} {s.title} {s.text}") for s in sections]
        self.bm25 = BM25Okapi(docs) if docs else None

    def search(self, query: str, k: int, filters: SearchFilters) -> list[Hit]:
        if not self.bm25:
            return []
        scores = self.bm25.get_scores(tokenize(query))
        ranked = sorted(range(len(scores)), key=lambda i: scores[i], reverse=True)
        hits = []
        for i in ranked:
            if scores[i] <= 0 or len(hits) >= k:
                break
            s = self.sections[i]
            if filters.allows(s.short, s.status):
                hits.append(Hit(s.id, float(scores[i]), "bm25"))
        return hits


@traced("bm25_search", run_type="retriever")
def bm25_search(index: BM25Index, query: str, k: int, filters: SearchFilters) -> list[Hit]:
    return index.search(query, k, filters)
