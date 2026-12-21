"""Typed records shared by the legal modules."""
from typing import Literal

from pydantic import BaseModel, Field

Verification = Literal["unverified", "machine_checked", "human_verified"]
MappingStatus = Literal[
    "direct_equivalent", "partial_equivalent", "multiple_corresponding", "consolidated", "split",
    "modified", "new_provision", "no_direct_equivalent", "not_yet_verified"]
MAPPING_STATUSES: tuple[str, ...] = MappingStatus.__args__  # type: ignore[attr-defined]
ChangeClass = Literal[
    "no_material_change_identified", "ingredients_changed", "mens_rea_changed", "punishment_changed",
    "procedural_requirement_changed", "evidence_requirement_changed", "partially_changed",
    "no_direct_equivalent", "insufficient_source_material", "not_legally_reviewed"]


class SourceRef(BaseModel):
    """Where a piece of statutory text came from. `document` is the exact file or notification."""
    authority: str = ""            # e.g. "India Code"
    document: str = ""             # file name / gazette number
    url: str = ""
    page: str = ""                 # page or paragraph, when known
    version_date: str = ""         # "as on" date printed on the document
    retrieved: str = ""            # date the text was ingested
    sha256: str = ""               # of the ingested text


class Clause(BaseModel):
    label: str                     # "(a)"
    text: str


class Subsection(BaseModel):
    label: str                     # "(4)"
    text: str
    clauses: list[Clause] = Field(default_factory=list)


class Provision(BaseModel):
    id: str                        # "BNS-318"
    act_short: str
    act_name: str
    year: int
    act_kind: Literal["central_act", "model_law", "old_law"] = "central_act"
    section_no: str
    chapter: str = ""
    heading: str
    text_original: str             # exactly as ingested; never edited
    text_retrieval: str            # text_original + logged OCR repairs only
    ocr_repairs: list[dict] = Field(default_factory=list)       # [{from,to,rule,status}]
    ocr_suspects: list[str] = Field(default_factory=list)       # tokens we could not repair safely
    preamble: str = ""             # text before "(1)"
    subsections: list[Subsection] = Field(default_factory=list)
    status: Literal["in_force", "omitted"] = "in_force"
    commencement: str = ""         # ISO date, "" when not recorded
    effective_date_note: str = ""
    amendments: list[dict] = Field(default_factory=list)
    as_on_raw: str = ""
    as_on: str = ""                # normalised "YYYY-MM-DD" or ""
    source: SourceRef = Field(default_factory=SourceRef)
    last_verified: str = ""        # date a person compared with the official text; "" = never
    verification_status: Verification = "unverified"

    def subsection(self, label: str) -> Subsection | None:
        want = label if label.startswith("(") else f"({label})"
        return next((s for s in self.subsections if s.label.lower() == want.lower()), None)
