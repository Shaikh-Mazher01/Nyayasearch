"""The state that travels through the LangGraph. Each node reads some keys and returns the keys it changed."""
import operator
from typing import Annotated, TypedDict


def merge_dicts(a: dict | None, b: dict | None) -> dict:
    return {**(a or {}), **(b or {})}


class GraphState(TypedDict, total=False):
    # ---- input ----
    question: str                  # cleaned, PII-masked question (original language)
    session_id: str | None
    filters: dict | None           # e.g. {"acts": ["BNS"]}
    cfg: dict                      # PipelineConfig as a dict (the on/off switches)
    # ---- guardrail ----
    blocked: bool
    refusal_reason: str            # empty | too_long | injection | unsafe | out_of_scope | needs_lawyer
    flags: Annotated[list[str], operator.add]     # warnings collected along the way
    # ---- understanding the question ----
    language: str                  # en | hinglish | hi
    english_question: str
    normalised_question: str       # "S. 420 IPC" rewritten as "Section 420 Indian Penal Code"
    refs: list[dict]               # section references the user typed
    mapped_refs: list[dict]        # new-law references found through the IPC->BNS table
    mapped_notes: list[str]
    # ---- routing ----
    route: str                     # lookup | mapping | situational | refused
    route_reason: str
    # ---- retrieval ----
    queries: list[str]
    hyde_text: str | None
    candidates: list[dict]
    pinned_ids: list[str]          # sections the user named explicitly - always included
    context_ids: list[str]         # final sections given to the LLM
    top_score: float | None        # best re-ranker score (used to decide a corrective retry)
    retries: int
    # ---- output ----
    answer: str
    cited_ids: list[str]
    citations: list[dict]
    # ---- observability ----
    timings: Annotated[dict, merge_dicts]    # milliseconds per node
    debug: Annotated[dict, merge_dicts]
