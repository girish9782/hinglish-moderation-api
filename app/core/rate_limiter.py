"""
Rate limiting setup.

Limits requests per `user_id` (not per IP) since the API contract already
requires a `user_id` in the request body — this is what protects the Gemini
fallback path from a denial-of-wallet attack (one user spamming unique
ambiguous messages to force LLM calls).
"""

from fastapi import Request
from slowapi import Limiter
from slowapi.util import get_remote_address

from app.core.config import get_settings

settings = get_settings()


def _user_id_key(request: Request) -> str:
    """
    Rate-limit key function. Tries to key by the `user_id` field in the JSON
    body; falls back to remote IP if the body can't be read (e.g. malformed
    request, which will fail validation anyway).
    """
    try:
        # request.state._body_json is stashed by a middleware in main.py
        # before slowapi evaluates the key, since request.json() is async
        # and slowapi's key func historically expected sync access.
        body = getattr(request.state, "body_json", None)
        if body and isinstance(body, dict) and body.get("user_id"):
            return f"user:{body['user_id']}"
    except Exception:
        pass
    return get_remote_address(request)


limiter = Limiter(
    key_func=_user_id_key,
    default_limits=[f"{settings.RATE_LIMIT_PER_MINUTE}/minute"],
)
