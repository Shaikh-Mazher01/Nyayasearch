"""POST /feedback - attaches the user's thumbs up/down to the LangSmith trace of that answer."""
import asyncio

from fastapi import APIRouter, Request

from app.schemas import FeedbackRequest, FeedbackResponse

router = APIRouter(tags=["feedback"])


@router.post("/feedback", response_model=FeedbackResponse)
async def feedback(body: FeedbackRequest, request: Request) -> FeedbackResponse:
    service = request.app.state.services.feedback
    outcome = await asyncio.to_thread(service.submit, body.run_id, body.key, body.score, body.comment)
    return FeedbackResponse(**outcome)
