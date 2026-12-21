"""Small data classes passed between retrieval steps."""
from dataclasses import dataclass, field


@dataclass
class Hit:
    section_id: str
    score: float
    source: str                 # "bm25" or "dense"


@dataclass
class Candidate:
    section_id: str
    score: float                # fused score
    sources: list[str] = field(default_factory=list)
    rerank_score: float | None = None


@dataclass
class RetrievalResult:
    candidates: list[Candidate]
    bm25: list[Hit] = field(default_factory=list)
    dense: list[Hit] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)   # e.g. 'dense_unavailable'
