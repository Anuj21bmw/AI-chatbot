import time
from collections.abc import AsyncIterator

import anthropic

from app.config import get_settings
from app.gateway.base import ChatUsage, ModelBackend

settings = get_settings()

# Placeholder pricing (USD per 1M tokens) — approximate, update with real Anthropic pricing.
ANTHROPIC_PRICE_PER_1M_INPUT = 3.00
ANTHROPIC_PRICE_PER_1M_OUTPUT = 15.00


def estimate_anthropic_cost(input_tokens: int, output_tokens: int) -> float:
    return (input_tokens / 1_000_000) * ANTHROPIC_PRICE_PER_1M_INPUT + (
        output_tokens / 1_000_000
    ) * ANTHROPIC_PRICE_PER_1M_OUTPUT


class AnthropicBackend(ModelBackend):
    name = "anthropic"

    def __init__(self, api_key: str | None = None, model: str | None = None):
        self._api_key = api_key or settings.ANTHROPIC_API_KEY
        self._model = model or settings.PRIMARY_MODEL
        self._client = anthropic.AsyncAnthropic(api_key=self._api_key, timeout=settings.ANTHROPIC_TIMEOUT_SECONDS)
        self._last_usage: ChatUsage | None = None

    @property
    def last_usage(self) -> ChatUsage | None:
        return self._last_usage

    async def stream_chat(self, messages: list[dict[str, str]]) -> AsyncIterator[str]:
        if not self._api_key:
            raise RuntimeError("ANTHROPIC_API_KEY is not configured")

        system_prompt = None
        anthropic_messages = []
        for m in messages:
            if m["role"] == "system":
                system_prompt = (system_prompt + "\n" + m["content"]) if system_prompt else m["content"]
            else:
                anthropic_messages.append({"role": m["role"], "content": m["content"]})

        start = time.monotonic()
        input_tokens = 0
        output_tokens = 0

        kwargs: dict = {
            "model": self._model,
            "max_tokens": settings.ANTHROPIC_MAX_TOKENS,
            "messages": anthropic_messages,
        }
        if system_prompt:
            kwargs["system"] = system_prompt

        async with self._client.messages.stream(**kwargs) as stream:
            async for event in stream:
                if event.type == "content_block_delta" and event.delta.type == "text_delta":
                    yield event.delta.text
                elif event.type == "message_start":
                    input_tokens = event.message.usage.input_tokens
                elif event.type == "message_delta":
                    output_tokens = event.usage.output_tokens

        latency_ms = int((time.monotonic() - start) * 1000)
        self._last_usage = ChatUsage(
            backend=self.name,
            model=self._model,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            latency_ms=latency_ms,
        )
