import logging
from collections.abc import AsyncIterator

from app.config import get_settings
from app.gateway.anthropic_backend import AnthropicBackend, estimate_anthropic_cost
from app.gateway.base import ChatUsage, ModelBackend
from app.gateway.vllm_backend import VLLMBackend

logger = logging.getLogger("app.gateway")
settings = get_settings()


class ModelGateway:
    """Tries the primary backend (Anthropic) first; falls back to vLLM on any
    exception or timeout so a transient Anthropic outage doesn't take chat down
    entirely when a self-hosted fallback is available."""

    def __init__(self, primary: ModelBackend | None = None, fallback: ModelBackend | None = None):
        self._primary = primary or AnthropicBackend()
        self._fallback = fallback
        if self._fallback is None and settings.VLLM_ENABLED:
            self._fallback = VLLMBackend()
        self._last_usage: ChatUsage | None = None
        self._last_backend_used: str | None = None

    @property
    def last_usage(self) -> ChatUsage | None:
        return self._last_usage

    async def stream_chat(self, messages: list[dict[str, str]]) -> AsyncIterator[str]:
        try:
            async for delta in self._primary.stream_chat(messages):
                yield delta
            self._last_usage = self._primary.last_usage
            self._last_backend_used = self._primary.name
            logger.info(
                "gateway_backend_success",
                extra={"backend": self._primary.name, "event": "primary_success"},
            )
            return
        except Exception as exc:
            logger.warning(
                "gateway_primary_failed",
                extra={"backend": self._primary.name, "error": str(exc), "event": "primary_failure"},
            )
            if self._fallback is None:
                raise

        async for delta in self._fallback.stream_chat(messages):
            yield delta
        self._last_usage = self._fallback.last_usage
        self._last_backend_used = self._fallback.name
        logger.info(
            "gateway_backend_success",
            extra={"backend": self._fallback.name, "event": "fallback_success"},
        )

    def estimate_cost(self, usage: ChatUsage) -> float:
        if usage.backend == "anthropic":
            return estimate_anthropic_cost(usage.input_tokens, usage.output_tokens)
        return 0.0
