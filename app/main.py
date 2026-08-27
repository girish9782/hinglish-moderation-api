import json
import logging

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded

from app.api import moderation
from app.core.config import get_settings
from app.core.rate_limiter import limiter

logging.basicConfig(level=logging.INFO)
settings = get_settings()

app = FastAPI(
    title=settings.APP_NAME,
    description="Hybrid rule-based + Gemini LLM fallback moderation API for Hinglish chat/reviews.",
    version="1.0.0",
)

app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)


@app.middleware("http")
async def stash_body_for_rate_limiter(request: Request, call_next):
    """
    slowapi's key_func needs synchronous access to the request, but the
    JSON body can only be read asynchronously. This middleware reads the
    body once (cheap — bodies are small) and stashes it on request.state so
    `_user_id_key` in core/rate_limiter.py can key by `user_id` instead of
    just IP.
    """
    if request.url.path.startswith("/api/v1/moderate") and request.method == "POST":
        body_bytes = await request.body()
        try:
            request.state.body_json = json.loads(body_bytes) if body_bytes else {}
        except json.JSONDecodeError:
            request.state.body_json = {}

        async def receive():
            return {"type": "http.request", "body": body_bytes, "more_body": False}

        request._receive = receive  # allow downstream handlers to re-read the body

    return await call_next(request)


app.include_router(moderation.router)


@app.get("/health", tags=["meta"])
async def health() -> JSONResponse:
    return JSONResponse({"status": "ok", "app": settings.APP_NAME, "env": settings.ENV})
