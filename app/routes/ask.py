"""POST /ask (JSON answer) and POST /ask/stream (Server-Sent Events).
Both routes are protected by the optional API_KEYS list (see app/security.py): with no keys configured they are open."""
import json
from dataclasses import asdict

from fastapi import APIRouter, Depends, Request
from fastapi.responses import StreamingResponse

from app.schemas import AskRequest, AskResponse
from app.security import require_api_key

router = APIRouter(tags=["ask"], dependencies=[Depends(require_api_key)])


def _filters(req: AskRequest) -> dict | None:
    return req.filters.model_dump(exclude_none=True) if req.filters else None


def _use_cache(req: AskRequest, request: Request) -> bool:
    return req.use_cache or not request.app.state.services.settings.allow_config_overrides


@router.post("/ask", response_model=AskResponse)
async def ask(req: AskRequest, request: Request) -> AskResponse:
    services = request.app.state.services
    result = await services.pipeline.ask(
        req.question, session_id=req.session_id, filters=_filters(req),
        config_overrides=req.config_overrides, debug=req.debug, use_cache=_use_cache(req, request))
    return AskResponse(**{k: v for k, v in asdict(result).items() if k != "timings"})


@router.post("/ask/stream")
async def ask_stream(req: AskRequest, request: Request) -> StreamingResponse:
    """Events:  meta (run_id) -> step (node finished) -> final (guarded answer + citations).
    With STREAM_DRAFT_TOKENS=true there are also `token` events (marked "draft": true) before `final`: that text has NOT
    passed the output guard or the claim check, so show it as a draft and replace it with `final`."""
    services = request.app.state.services

    async def events():
        async for event in services.pipeline.ask_stream(
                req.question, session_id=req.session_id, filters=_filters(req),
                config_overrides=req.config_overrides, debug=req.debug, use_cache=_use_cache(req, request)):
            yield f"event: {event['type']}\ndata: {json.dumps(event, ensure_ascii=False)}\n\n"

    return StreamingResponse(events(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})
