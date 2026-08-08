from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import get_settings
from app.observability import RequestContextMiddleware, configure_logging
from app.redis_client import close_redis, get_redis
from app.routers import auth, chat, conversations, usage

settings = get_settings()


@asynccontextmanager
async def lifespan(app: FastAPI):
    configure_logging()
    try:
        await get_redis().ping()
    except Exception:
        pass
    yield
    await close_redis()


app = FastAPI(title="Chatbot API", version="1.0.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.add_middleware(RequestContextMiddleware)

app.include_router(auth.router)
app.include_router(conversations.router)
app.include_router(chat.router)
app.include_router(usage.router)


@app.get("/health")
async def health() -> dict:
    return {"status": "ok"}
