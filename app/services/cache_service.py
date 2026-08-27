"""
Redis cache wrapper.

Everything else in the codebase talks to the cache through
`get_cached_result` / `set_cached_result` only — if the backend ever changes
(e.g. to Memcached or DynamoDB), this is the only file that needs to change.

Cache key = sha256 hash of the *normalized* text, so trivial whitespace/case
differences still hit the cache.
"""

import hashlib
import json
import logging
from typing import Optional

import redis.asyncio as redis

from app.core.config import get_settings
from app.schemas.moderation import ModerationResponse

logger = logging.getLogger(__name__)
settings = get_settings()

_redis_client: Optional[redis.Redis] = None


def _get_client() -> redis.Redis:
    global _redis_client
    if _redis_client is None:
        _redis_client = redis.from_url(settings.REDIS_URL, decode_responses=True)
    return _redis_client


def _cache_key(text: str) -> str:
    normalized = text.strip().lower()
    digest = hashlib.sha256(normalized.encode("utf-8")).hexdigest()
    return f"moderation:{digest}"


async def get_cached_result(text: str) -> Optional[ModerationResponse]:
    """Returns a cached ModerationResponse, or None on a miss / Redis error.

    Redis being unavailable should degrade gracefully (fall through to the
    rest of the pipeline) rather than break the API.
    """
    try:
        client = _get_client()
        raw = await client.get(_cache_key(text))
        if raw is None:
            return None
        data = json.loads(raw)
        # The cached "source" reflects how it was *originally* resolved;
        # the pipeline overrides it to "cache" for the actual response.
        return ModerationResponse(**data)
    except Exception as exc:  # noqa: BLE001
        logger.warning("Redis GET failed, treating as cache miss: %s", exc)
        return None


async def set_cached_result(text: str, result: ModerationResponse) -> None:
    """Best-effort cache write. Failures are logged, never raised."""
    try:
        client = _get_client()
        await client.set(
            _cache_key(text),
            result.model_dump_json(),
            ex=settings.CACHE_TTL_SECONDS,
        )
    except Exception as exc:  # noqa: BLE001
        logger.warning("Redis SET failed, continuing without caching: %s", exc)
