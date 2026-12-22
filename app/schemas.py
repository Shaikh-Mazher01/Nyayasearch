"""Request and response models (Pydantic). FastAPI uses them to validate input and to build /docs."""
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

ActCode = Annotated[str, StringConstraints(pattern=r"^[A-Za-z]{2,8}$")]


class AskFilters(BaseModel):
    """Search filters. Wrong types or unknown keys get a 422 instead of a silent empty search."""
    model_config = ConfigDict(extra="forbid")
    acts: list[ActCode] | None = None
    act: ActCode | None = None
    include_omitted: bool = False


class AskRequest(BaseModel):
    question: str = Field(min_length=1, max_length=2000, examples=["My landlord is not returning my deposit"])
    session_id: str | None = Field(default=None, max_length=64, pattern=r"^[A-Za-z0-9_.:-]*$",
                                   description="Groups requests of one user session in LangSmith")
    filters: AskFilters | None = Field(default=None, examples=[{"acts": ["BNS", "ITA"]}])
    debug: bool = Field(default=False, description="Return rewritten queries, retrieved ids and timings")
    use_cache: bool = Field(default=True, description="False skips the response caches. Honoured only when "
                                                       "ALLOW_CONFIG_OVERRIDES=true (benchmarks), so callers cannot raise your LLM bill")
    config_overrides: dict | None = Field(
        default=None, description="Change PipelineConfig flags for one request. Ignored unless ALLOW_CONFIG_OVERRIDES=true")


class Citation(BaseModel):
    id: str
    act_name: str
    short: str
    section_no: str
    title: str
    snippet: str
    as_on: str = ""
    old_equivalent_section: str = ""


class AskResponse(BaseModel):
    answer: str
    citations: list[Citation]
    run_id: str = Field(description="LangSmith run id - send it back to /feedback")
    route: str
    language: str
    flags: list[str]
    latency_ms: float
    debug: dict | None = None


class SectionBrief(BaseModel):
    id: str
    short: str
    section_no: str
    title: str
    available: bool = True        # False when the section is not in our index


class SubsectionMapping(BaseModel):
    """One old provision -> one new provision, down to the subsection."""
    old_ref: str                                   # "420" or "65B(4)"
    new_ref: str                                   # "318(4)"
    topic: str = ""
    ingredients_changed: bool | None = None        # None = not reviewed (NOT the same as "unchanged")
    mens_rea_changed: bool | None = None
    punishment_old: str | None = None
    punishment_new: str | None = None
    punishment_changed: bool | None = None
    note: str = ""
    verified: bool = False


class MappingResponse(BaseModel):
    old_act: str
    old_section: str
    new_act: str
    new_sections: list[SectionBrief]
    note: str = ""
    verified: bool = True
    old_act_name: str = ""
    subsections: list[SubsectionMapping] = Field(default_factory=list)   # empty = section level only


class FeedbackRequest(BaseModel):
    run_id: str = Field(description="The run_id returned by /ask")
    key: Literal["user_helpful", "wrong_section", "unclear_answer"] = "user_helpful"
    score: float = Field(ge=0, le=1, description="1 = thumbs up, 0 = thumbs down")
    comment: str | None = Field(default=None, max_length=1000)


class FeedbackResponse(BaseModel):
    stored_locally: bool
    sent_to_langsmith: bool
    reason: str | None = None


class IngestResponse(BaseModel):
    short: str
    sections: int
    missing_sections: list[int]
    vectors_indexed: int
    quarantined: list[str] = Field(default_factory=list, description="sections skipped: possible prompt injection")
    backup: str | None = None


class HealthResponse(BaseModel):
    status: str
    version: str
    sections_loaded: int
    acts: dict[str, int]
    tracing_enabled: bool
    ready: bool
    missing_config: list[str]
