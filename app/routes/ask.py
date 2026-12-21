"""POST /ask (JSON answer) and POST /ask/stream (Server-Sent Events)."""
import json
from dataclasses import asdict

from fastapi import APIRouter, Request
from fastapi.responses import StreamingResponse

from app.schemas import AskRequest, AskResponse

router = APIRouter(tags=["ask"])


def _filters(req: AskRequest) -> dict | None:
    return req.filters.model_dump(exclude_none=True) if req.filters else None


@router.post("/ask", response_model=AskResponse)
async def ask(req: AskRequest, request: Request) -> AskResponse:
    services = request.app.state.services
    result = await services.pipeline.ask(
        req.question, session_id=req.session_id, filters=_filters(req),
        config_overrides=req.config_overrides, debug=req.debug)
    return AskResponse(**{k: v for k, v in asdict(result).items() if k != "timings"})


@router.post("/ask/stream")
async def ask_stream(req: AskRequest, request: Request) -> StreamingResponse:
    """Events:  meta (run_id) -> step (node finished) -> token (answer text) -> final (guarded answer + citations).
    Replace the streamed text with the `final` answer: the output guardrail may have edited it."""
    services = request.app.state.services

    async def events():
        async for event in services.pipeline.ask_stream(
                req.question, session_id=req.session_id, filters=_filters(req),
                config_overrides=req.config_overrides, debug=req.debug):
            yield f"event: {event['type']}\ndata: {json.dumps(event, ensure_ascii=False)}\n\n"

    return StreamingResponse(events(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})
