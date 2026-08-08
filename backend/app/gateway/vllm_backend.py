import time
from collections.abc import AsyncIterator

from openai import AsyncOpenAI

from app.config import get_settings
from app.gateway.base import ChatUsage, ModelBackend

settings = get_settings()


class VLLMBackend(ModelBackend):
    name = "vllm"

    def __init__(self, base_url: str | None = None, model: str | None = None):
        self._base_url = base_url or settings.VLLM_BASE_URL
        self._model = model or settings.VLLM_MODEL
        self._client = AsyncOpenAI(
            base_url=self._base_url,
            api_key="not-needed-for-vllm",
            timeout=settings.VLLM_TIMEOUT_SECONDS,
        )
        self._last_usage: ChatUsage | None = None

    @property
    def last_usage(self) -> ChatUsage | None:
        return self._last_usage

    async def stream_chat(self, messages: list[dict[str, str]]) -> AsyncIterator[str]:
        start = time.monotonic()
        input_tokens = 0
        output_tokens = 0

        stream = await self._client.chat.completions.create(
            model=self._model,
            messages=messages,
            stream=True,
            stream_options={"include_usage": True},
        )
        async for chunk in stream:
            if chunk.usage:
                input_tokens = chunk.usage.prompt_tokens or input_tokens
                output_tokens = chunk.usage.completion_tokens or output_tokens
            if chunk.choices:
                delta = chunk.choices[0].delta
                if delta and delta.content:
                    yield delta.content

        latency_ms = int((time.monotonic() - start) * 1000)
        self._last_usage = ChatUsage(
            backend=self.name,
            model=self._model,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            latency_ms=latency_ms,
        )
