"""
The orchestrator. This is the one function api/moderation.py calls.

Flow:
  1. Redis cache lookup (cost: 0)
  2. Regex/keyword fast-path (cost: 0)
  3. Gemini LLM fallback, only if fast-path confidence is LOW (cost: 1 call)

Every path writes back to the cache (except cache hits, obviously) so a
repeated message never pays the LLM cost twice.
"""

import logging

from app.schemas.moderation import ModerationResponse
from app.services import cache_service, gemini_service
from app.services.fast_path import check_message

logger = logging.getLogger(__name__)


async def moderate_text(text: str) -> ModerationResponse:
    # [1] Cache
    cached = await cache_service.get_cached_result(text)
    if cached is not None:
        return cached.model_copy(update={"source": "cache"})

    # [2] Rule-based fast path
    fast_result = check_message(text)

    if fast_result.confidence == "high":
        response = ModerationResponse(
            is_flagged=fast_result.is_flagged,
            category=fast_result.category,
            cleaned_text=fast_result.cleaned_text,
            explanation=fast_result.explanation,
            source="rule_based",
            confidence="high",
        )
        await cache_service.set_cached_result(text, response)
        return response

    # [3] Gemini fallback (only reached on LOW confidence)
    response = await gemini_service.classify_with_gemini(text)
    await cache_service.set_cached_result(text, response)
    return response
