# Chatbot

A production-shaped, ChatGPT-like multi-turn chat application: React frontend, FastAPI backend with SSE streaming, Postgres-backed conversation history, Redis-backed rate limiting, and a model gateway that calls Anthropic as the primary backend with an optional self-hosted vLLM fallback.

## Architecture

```
┌───────────┐   POST /chat/{id}/stream (SSE)   ┌───────────────┐
│  React    │ ───────────────────────────────▶ │   FastAPI     │
│  (Vite)   │ ◀─────────────────────────────── │   backend     │
└───────────┘         streamed tokens           └──────┬────────┘
                                                         │
                          ┌──────────────────────────────┼──────────────────────┐
                          ▼                              ▼                      ▼
                   ┌─────────────┐               ┌───────────────┐      ┌─────────────┐
                   │  Postgres   │               │     Redis     │      │ Model Gateway│
                   │ conversations│              │ rate limiting │      │  (router.py) │
                   │  & messages │               │  (& summary   │      └──────┬───────┘
                   │  UsageLog   │               │    caching)   │             │
                   └─────────────┘               └───────────────┘     ┌───────┴────────┐
                                                                        ▼                ▼
                                                                 ┌────────────┐   ┌────────────┐
                                                                 │  Anthropic │   │   vLLM     │
                                                                 │  (primary) │   │ (fallback, │
                                                                 └────────────┘   │  optional, │
                                                                                  │  GPU host) │
                                                                                  └────────────┘
```

**Request flow**: client POSTs a message to `/chat/{conversation_id}/stream` → backend loads message history from Postgres → `history.py` builds the prompt within a token budget (truncation or summarization, see below) → `ModelGateway` streams from Anthropic, falling back to vLLM on error/timeout → tokens are forwarded to the client over SSE as they arrive → once the stream ends, the full assistant message and a `UsageLog` row (tokens, latency, backend, estimated cost) are persisted server-side via a background task, so persistence isn't lost if the client disconnects mid-stream.

## Repo layout

- `backend/` — FastAPI app, SQLAlchemy models, Alembic migrations, model gateway, tests
- `frontend/` — Vite + React + TypeScript chat UI
- `infra/docker-compose.yml` — Postgres, Redis, backend, frontend, and an optional GPU-only vLLM service

## Running locally

### With Docker Compose (recommended)

```bash
cp backend/.env.example backend/.env
# edit backend/.env and set ANTHROPIC_API_KEY

cd infra
docker compose up --build
```

This starts Postgres, Redis, the backend (runs `alembic upgrade head` on boot, then `uvicorn`), and the frontend. The `vllm` service is behind the `gpu` Compose profile and won't start by default — it needs an actual GPU host:

```bash
docker compose --profile gpu up --build
```

If vLLM isn't running, the gateway still works fine using Anthropic alone; it only falls back to vLLM on a primary-backend failure. Set `VLLM_ENABLED=false` in `backend/.env` to disable the fallback path entirely.

Frontend: http://localhost:5173
Backend: http://localhost:8000 (health check at `/health`)

### Without Docker (backend)

```bash
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env   # set ANTHROPIC_API_KEY, point DATABASE_URL/REDIS_URL at local services
alembic upgrade head
uvicorn app.main:app --reload
```

### Without Docker (frontend)

```bash
cd frontend
npm install
cp .env.example .env   # VITE_API_BASE_URL=http://localhost:8000
npm run dev
```

## Required environment variables (`backend/.env`)

| Variable | Purpose |
|---|---|
| `DATABASE_URL` | Postgres connection string (asyncpg) |
| `REDIS_URL` | Redis connection string |
| `JWT_SECRET` | Secret for signing access/refresh tokens — **change in production** |
| `ANTHROPIC_API_KEY` | **Required.** Primary model backend won't work without it |
| `PRIMARY_MODEL` | Anthropic model id, defaults to `claude-sonnet-5` |
| `VLLM_ENABLED`, `VLLM_BASE_URL`, `VLLM_MODEL` | Optional self-hosted fallback backend (OpenAI-compatible API) |
| `HISTORY_STRATEGY` | `truncate` (default) or `summarize` — see below |
| `CONTEXT_TOKEN_BUDGET` | Token budget reserved for conversation history in each prompt |
| `RATE_LIMIT_REQUESTS_PER_MINUTE` | Per-user chat rate limit, enforced via Redis |

See `backend/.env.example` for the full list.

## History management: truncation vs. summarization

Conversation history grows every turn and eventually exceeds the model's context window, and since the full history is resent on every turn, unmanaged growth is also the single biggest avoidable cost driver in a naive implementation. `backend/app/history.py` implements both strategies behind the `HISTORY_STRATEGY` config flag:

- **`truncate`** — keeps as many of the most recent messages as fit in `CONTEXT_TOKEN_BUDGET`, dropping the oldest first. Cheap, no extra latency or LLM calls, but early conversation context is lost outright once dropped.
- **`summarize`** — when history overflows the budget, the oldest overflow messages are folded into a running summary (stored on the `Conversation.summary` column) via one extra call to the model gateway; the prompt sent to the primary model is then `[summary] + [most recent messages that fit the budget]`. Preserves the gist of earlier context at the cost of an extra LLM call's latency/cost per compression, and summarization itself can lose nuance.

Pick based on typical conversation length for your use case: short-lived conversations rarely hit the budget at all (either strategy is a no-op), and long-running ones need to weigh "some early detail is gone" (truncate) against "extra cost/latency per compression, but more of the gist survives" (summarize).

Debugging context-limit issues: check actual token counts of the constructed prompt (`tokenizer.py`) against the model's context limit — not raw message count, since message sizes vary widely.

## Observability & cost tracking

`app/observability.py` assigns a request id per request and logs structured JSON lines (request id, user id, conversation id, latency, input/output tokens, backend used, estimated cost) for every chat turn. Per-user cumulative usage is available at `GET /usage/me`. Because full history is resent each turn, cost per conversation grows faster than linearly with turn count unless truncation/summarization keeps the resent payload bounded — the usage endpoint and per-turn logs make that growth visible.

## Tests

```bash
cd backend
source .venv/bin/activate
python -m pytest -q
```

Covers the JWT auth flow (`test_auth.py`) and both history strategies, including the summarization path with a mocked model backend (`test_history.py`).

## Scope notes

Deliberately out of scope, per the original spec: RAG/vector search (would sit in a separate system layered on top of this one), multi-tenant orgs, billing UI, and an admin panel.
