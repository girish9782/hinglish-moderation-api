from fastapi import APIRouter, Request

from app.core.rate_limiter import limiter, settings
from app.schemas.moderation import ModerationRequest, ModerationResponse
from app.services.moderation_pipeline import moderate_text

router = APIRouter(prefix="/api/v1", tags=["moderation"])


@router.post("/moderate", response_model=ModerationResponse)
@limiter.limit(f"{settings.RATE_LIMIT_PER_MINUTE}/minute")
async def moderate(request: Request, payload: ModerationRequest) -> ModerationResponse:
    """
    Moderate a single message.

    Runs cache -> rule-based fast-path -> Gemini fallback, in that order,
    stopping as soon as any layer is confident. See README for the full
    architecture.
    """
    return await moderate_text(payload.text)
