"""
Gemini LLM fallback.

Only called when the fast-path rule engine returns LOW confidence — i.e.
genuinely ambiguous, code-mixed, or sarcastic Hinglish text.

The prompt forces strict JSON output so the response can be parsed directly
into a ModerationResponse without any free-text cleanup.
"""

import json
import logging
import re

import google.generativeai as genai

from app.core.config import get_settings
from app.schemas.moderation import ModerationResponse

logger = logging.getLogger(__name__)
settings = get_settings()

_configured = False


def _ensure_configured() -> None:
    global _configured
    if not _configured:
        if not settings.GEMINI_API_KEY:
            raise RuntimeError(
                "GEMINI_API_KEY is not set. Add it to your .env file (see .env.example)."
            )
        genai.configure(api_key=settings.GEMINI_API_KEY)
        _configured = True


SYSTEM_PROMPT = """You are a content moderation classifier for a Hinglish \
(Hindi-English code-mixed, written in Roman letters) chat/review platform.

Classify the user's message and respond with ONLY a single JSON object — no \
markdown fences, no preamble, no explanation outside the JSON. The JSON \
object must have exactly these keys:

{
  "is_flagged": boolean,
  "category": one of "clean", "profanity", "spam", "harassment", "other",
  "cleaned_text": string,   // original text with any bad words masked with asterisks of the same length; identical to input if nothing to mask
  "explanation": string     // one short sentence explaining the verdict
}

Guidelines:
- Judge tone and intent, not just individual words — casual banter between \
friends using mild slang is usually "clean" even if it sounds harsh in \
isolation.
- "profanity" = contains abusive/vulgar language without a clear target.
- "harassment" = targets, threatens, or demeans a specific person.
- "spam" = promotional links, scams, repetitive junk.
- "other" = flag-worthy but doesn't fit the above (e.g. off-topic, unclear).
- If genuinely clean, is_flagged must be false and category must be "clean".
"""


def _extract_json(raw_text: str) -> dict:
    """Gemini is instructed to return raw JSON, but strip markdown fences
    defensively in case the model wraps it anyway."""
    cleaned = raw_text.strip()
    cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", cleaned, flags=re.MULTILINE).strip()
    match = re.search(r"\{.*\}", cleaned, flags=re.DOTALL)
    if not match:
        raise ValueError(f"No JSON object found in Gemini response: {raw_text!r}")
    return json.loads(match.group(0))


async def classify_with_gemini(text: str) -> ModerationResponse:
    _ensure_configured()

    model = genai.GenerativeModel(
        model_name=settings.GEMINI_MODEL,
        system_instruction=SYSTEM_PROMPT,
    )

    try:
        response = await model.generate_content_async(
            f"Message to classify:\n{text}",
            generation_config={"response_mime_type": "application/json"},
        )
        parsed = _extract_json(response.text)

        return ModerationResponse(
            is_flagged=bool(parsed["is_flagged"]),
            category=parsed["category"],
            cleaned_text=parsed.get("cleaned_text", text),
            explanation=parsed.get("explanation", "Classified by Gemini"),
            source="gemini_llm",
            confidence="high",
        )
    except Exception as exc:  # noqa: BLE001
        logger.error("Gemini classification failed: %s", exc)
        # Fail safe: don't silently mark ambiguous content as clean when the
        # LLM call itself breaks. Flag it as "other" for human review instead.
        return ModerationResponse(
            is_flagged=True,
            category="other",
            cleaned_text=text,
            explanation="Gemini classification failed; flagged for manual review",
            source="gemini_llm",
            confidence="low",
        )
