from unittest.mock import AsyncMock, patch

import pytest

from app.schemas.moderation import ModerationResponse
from app.services.moderation_pipeline import moderate_text


@pytest.mark.asyncio
async def test_pipeline_returns_rule_based_result_without_calling_gemini():
    with patch("app.services.cache_service.get_cached_result", new=AsyncMock(return_value=None)), \
         patch("app.services.cache_service.set_cached_result", new=AsyncMock()), \
         patch("app.services.gemini_service.classify_with_gemini", new=AsyncMock()) as mock_gemini:

        result = await moderate_text("This session was really helpful, thank you!")

        assert result.source == "rule_based"
        assert result.category == "clean"
        mock_gemini.assert_not_called()


@pytest.mark.asyncio
async def test_pipeline_escalates_to_gemini_when_ambiguous():
    fake_gemini_response = ModerationResponse(
        is_flagged=False,
        category="other",
        cleaned_text="yaar tu bhi na kabhi kabhi bilkul ****** karta hai but chill respect",
        explanation="Casual banter between friends, mild slang",
        source="gemini_llm",
        confidence="high",
    )

    with patch("app.services.cache_service.get_cached_result", new=AsyncMock(return_value=None)), \
         patch("app.services.cache_service.set_cached_result", new=AsyncMock()) as mock_set_cache, \
         patch("app.services.gemini_service.classify_with_gemini", new=AsyncMock(return_value=fake_gemini_response)) as mock_gemini:

        result = await moderate_text(
            "yaar tu bhi na kabhi kabhi bilkul bakchodi karta hai but chill respect"
        )

        assert result.source == "gemini_llm"
        mock_gemini.assert_called_once()
        mock_set_cache.assert_called_once()


@pytest.mark.asyncio
async def test_pipeline_returns_cached_result_and_skips_everything_else():
    cached_response = ModerationResponse(
        is_flagged=True,
        category="spam",
        cleaned_text="click here",
        explanation="cached verdict",
        source="rule_based",
        confidence="high",
    )

    with patch("app.services.cache_service.get_cached_result", new=AsyncMock(return_value=cached_response)), \
         patch("app.services.gemini_service.classify_with_gemini", new=AsyncMock()) as mock_gemini:

        result = await moderate_text("click here http://free-prize.win")

        assert result.source == "cache"
        mock_gemini.assert_not_called()
