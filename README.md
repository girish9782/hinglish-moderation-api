# Hinglish Moderation API

Hybrid rule-based + Gemini LLM fallback content moderation for Hinglish
(Hindi-English code-mixed) chat, reviews, and comments — with Redis caching
and per-user rate limiting.

## Architecture

```
Client
  |
  v
FastAPI endpoint --> Rate Limiter (per user_id, default 30 req/min)
  |
  v
[1] Redis cache lookup        HIT  -> return cached result (cost: 0)
  | MISS
  v
[2] Regex/keyword fast-path   HIGH confidence -> return + cache (cost: 0)
  | LOW confidence
  v
[3] Gemini LLM fallback       -> return + cache (cost: 1 LLM call)
```

## Quickstart (Docker)

```bash
cp .env.example .env
# edit .env and set GEMINI_API_KEY

docker compose up --build
```

The API is live at `http://localhost:8000`. Interactive docs at
`http://localhost:8000/docs`.

## Quickstart (local, no Docker)

Requires a local or remote Redis instance.

```bash
python -m venv venv
source venv/bin/activate       # Windows: venv\Scripts\activate
pip install -r requirements.txt

cp .env.example .env
# edit .env: set GEMINI_API_KEY and REDIS_URL (e.g. redis://localhost:6379/0)

uvicorn app.main:app --reload
```

## API

### `POST /api/v1/moderate`

**Request**

```json
{
  "text": "yaar ye class bakwas thi",
  "user_id": "user_10432",
  "context": "course_review"
}
```

`context` is optional: `chat` | `course_review` | `comment`.

**Response**

```json
{
  "is_flagged": true,
  "category": "profanity",
  "cleaned_text": "yaar ye class ****** thi",
  "explanation": "Contains a Hinglish profanity term",
  "source": "rule_based",
  "confidence": "high"
}
```

| Field | Meaning |
|---|---|
| `is_flagged` | `true` if the message should be hidden/reviewed |
| `category` | `clean` \| `profanity` \| `spam` \| `harassment` \| `other` |
| `cleaned_text` | Safe-to-display version, bad words masked |
| `explanation` | One-line reason, useful for a moderator dashboard |
| `source` | `cache` \| `rule_based` \| `gemini_llm` — key field for cost tracking |
| `confidence` | Always `high` in the final response |

### `GET /health`

Basic liveness check.

## Rate limiting

Requests are limited per `user_id` (not per IP), since `user_id` is required
in the request body. Default: 30 requests/minute, configurable via
`RATE_LIMIT_PER_MINUTE` in `.env`. Exceeding the limit returns HTTP `429`.

## Extending the profanity/spam wordlist

Edit `app/data/profanity_wordlist.json` — no code deploy needed, just an
app restart (or a reload if you wire in hot-reloading later).

## Tests

```bash
pytest
```

- `tests/test_fast_path.py` — unit tests for the regex/keyword rule engine
  (no Redis or Gemini key required).
- `tests/test_pipeline.py` — integration tests for the cache -> rules -> LLM
  orchestration, with Gemini and Redis mocked out.

## Cost tracking

Every response's `source` field tells you exactly which layer resolved the
message. Aggregate that field over time (e.g. in your moderator dashboard or
logs) to measure what percentage of traffic never touched Gemini — that's
the core cost-optimization metric for this project.

## Project structure

```
hinglish-moderation-api/
|-- app/
|   |-- main.py                    # FastAPI entrypoint, mounts routers & rate limiter
|   |-- api/moderation.py          # POST /api/v1/moderate route handler
|   |-- core/
|   |   |-- config.py              # env-based settings
|   |   `-- rate_limiter.py        # slowapi setup, keyed by user_id
|   |-- services/
|   |   |-- fast_path.py           # regex + keyword rule engine
|   |   |-- cache_service.py       # Redis get/set wrapper
|   |   |-- gemini_service.py      # Gemini prompt + call + JSON parsing
|   |   `-- moderation_pipeline.py # orchestrator: cache -> fast_path -> gemini
|   |-- schemas/moderation.py      # Pydantic request/response models
|   `-- data/profanity_wordlist.json
|-- tests/
|-- Dockerfile
|-- docker-compose.yml
|-- requirements.txt
|-- .env.example
`-- README.md
```
