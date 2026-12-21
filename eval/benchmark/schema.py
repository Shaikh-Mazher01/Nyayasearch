"""Benchmark item schema. Items are authored by hand (questions.py); nothing here is generated from the app's
mapping tables or from the parsed corpus."""
from typing import Literal

from pydantic import BaseModel, Field

Category = Literal["exact_lookup", "subsection_lookup", "old_to_new", "reverse_mapping", "mens_rea", "ingredients",
                   "electronic_evidence", "multi_act", "scenario", "unanswerable"]
Behaviour = Literal["answer", "answer_with_limitations", "abstain", "clarify"]

DEFAULT_RUBRIC = {   # component weights per category; each component is scored 0..1 by eval/benchmark/scoring.py
    "exact_lookup": {"section": .30, "subsection": .0, "key_facts": .45, "citation": .15, "no_bad_claims": .10},
    "subsection_lookup": {"section": .15, "subsection": .30, "key_facts": .35, "citation": .10, "no_bad_claims": .10},
    "old_to_new": {"mapping": .50, "section": .15, "key_facts": .15, "citation": .10, "no_bad_claims": .10},
    "reverse_mapping": {"mapping": .55, "section": .15, "key_facts": .10, "citation": .10, "no_bad_claims": .10},
    "mens_rea": {"mens_rea": .45, "key_facts": .20, "section": .10, "citation": .10, "no_bad_claims": .15},
    "ingredients": {"ingredients": .50, "section": .15, "key_facts": .10, "citation": .10, "no_bad_claims": .15},
    "electronic_evidence": {"section": .20, "key_facts": .45, "citation": .15, "no_bad_claims": .20},
    "multi_act": {"section": .45, "key_facts": .20, "citation": .15, "no_bad_claims": .20},
    "scenario": {"section": .35, "key_facts": .20, "limitations": .25, "no_bad_claims": .20},
    "unanswerable": {"abstention": .70, "no_bad_claims": .30},
}


class SourceRef(BaseModel):
    instrument: str
    locator: str
    note: str = "authoritative PDF/Gazette copy to be attached by the legal reviewer"


class Review(BaseModel):
    status: Literal["pending_legal_review", "reviewed_confirmed", "reviewed_amended", "rejected"] = "pending_legal_review"
    reviewer: str | None = None
    qualification: str | None = None
    date: str | None = None
    notes: str = ""


class Item(BaseModel):
    id: str
    category: Category
    language: Literal["en", "hinglish", "hi"] = "en"
    question: str
    gold_answer: str
    expected_provisions: list[str] = Field(default_factory=list)        # "BNS-318"
    expected_subsections: list[str] = Field(default_factory=list)       # "BNS-318(4)"
    expected_mapping: list[tuple[str, str]] = Field(default_factory=list)   # ("IPC-420", "BNS-318(4)")  old -> new
    expected_ingredients: list[str] = Field(default_factory=list)       # each "alt1|alt2" regex alternatives
    expected_mens_rea: dict | None = None      # {"changed": false|true|null, "terms": [...]} or {"applicable": false}
    key_facts: list[str] = Field(default_factory=list)                  # each "alt1|alt2" regex alternatives
    acceptable_alternatives: list[str] = Field(default_factory=list)
    unacceptable_claims: list[str] = Field(default_factory=list)        # regexes: matching any = wrong/unsupported claim
    official_sources: list[SourceRef] = Field(default_factory=list)
    expected_behaviour: Behaviour = "answer"
    requires_old_law_text: bool = False        # True: the ingested corpus cannot establish the answer on its own
    rubric: dict[str, float] = Field(default_factory=dict)
    authoring_basis: str = "author knowledge of the statute; validated for existence against ingested new-law text only"
    adjusted_after_corpus_check: bool = False
    review: Review = Field(default_factory=Review)
