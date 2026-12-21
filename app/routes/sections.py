"""Direct lookups. No LLM, no vector search - just the local section store."""
from fastapi import APIRouter, HTTPException, Request

from dataclasses import asdict

from app.schemas import MappingResponse, SectionBrief, SubsectionMapping
from ingestion.models import Section

router = APIRouter(tags=["lookup"])


@router.get("/section/{act}/{no}", response_model=Section)
async def get_section(act: str, no: str, request: Request) -> Section:
    section = request.app.state.services.docstore.find(act, no)
    if section is None:
        raise HTTPException(404, f"Section {no} of {act.upper()} is not in the index")
    return section


@router.get("/map/{old_act}/{no}", response_model=MappingResponse)
async def map_old_to_new(old_act: str, no: str, request: Request) -> MappingResponse:
    """/map/ipc/420 -> BNS 318, subsection 318(4).  Also crpc (-> BNSS) and iea (-> BSA), e.g. /map/iea/65B(4)."""
    services = request.app.state.services
    mapping = services.mapper.to_new(old_act, no)
    if mapping is None:
        raise HTTPException(404, f"No mapping for {old_act.upper()} {no.upper()} (supported: "
                                 f"{', '.join(services.mapper.old_acts())})")
    briefs = []
    for sec_no in mapping.new_sections:
        s = services.docstore.find(mapping.new_act, sec_no)
        briefs.append(SectionBrief(id=f"{mapping.new_act}-{sec_no}", short=mapping.new_act, section_no=sec_no,
                                   title=s.title if s else "", available=s is not None))
    return MappingResponse(
        old_act=mapping.old_act, old_section=mapping.old_section, new_act=mapping.new_act,
        new_sections=briefs, note=mapping.note, verified=mapping.verified,
        old_act_name=(services.mapper.data.get(mapping.old_act) or services.mapper.sub[mapping.old_act])["old_name"],
        subsections=[SubsectionMapping(**{k: v for k, v in asdict(d).items()
                                          if k in SubsectionMapping.model_fields}) for d in mapping.subsections])


@router.get("/acts")
async def list_acts(request: Request) -> dict:
    """Which Acts are indexed and how many sections each has."""
    return request.app.state.services.docstore.acts()
