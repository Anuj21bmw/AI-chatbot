from functools import lru_cache
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    ENV: str = "development"

    DATABASE_URL: str = "postgresql+asyncpg://chatbot:chatbot@localhost:5432/chatbot"
    REDIS_URL: str = "redis://localhost:6379/0"

    JWT_SECRET: str = "change-me-in-production"
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30
    REFRESH_TOKEN_EXPIRE_DAYS: int = 14

    ANTHROPIC_API_KEY: str = ""
    PRIMARY_MODEL: str = "claude-sonnet-5"
    ANTHROPIC_MAX_TOKENS: int = 1024
    ANTHROPIC_TIMEOUT_SECONDS: float = 30.0

    VLLM_BASE_URL: str = "http://localhost:8001/v1"
    VLLM_MODEL: str = "meta-llama/Llama-3-8b-instruct"
    VLLM_ENABLED: bool = True
    VLLM_TIMEOUT_SECONDS: float = 30.0

    HISTORY_STRATEGY: Literal["truncate", "summarize"] = "truncate"
    CONTEXT_TOKEN_BUDGET: int = 6000
    SUMMARY_TRIGGER_OVERFLOW_TOKENS: int = 500

    RATE_LIMIT_REQUESTS_PER_MINUTE: int = 20

    CORS_ORIGINS: str = "http://localhost:5173"

    @property
    def cors_origins_list(self) -> list[str]:
        return [o.strip() for o in self.CORS_ORIGINS.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
