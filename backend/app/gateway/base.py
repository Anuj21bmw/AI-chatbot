from abc import ABC, abstractmethod
from collections.abc import AsyncIterator
from dataclasses import dataclass


@dataclass
class ChatUsage:
    backend: str
    model: str
    input_tokens: int
    output_tokens: int
    latency_ms: int


class ModelBackend(ABC):
    name: str

    @abstractmethod
    def stream_chat(self, messages: list[dict[str, str]]) -> AsyncIterator[str]:
        """Yields text deltas. After the async generator is exhausted, `last_usage` is populated."""
        raise NotImplementedError

    @property
    @abstractmethod
    def last_usage(self) -> ChatUsage | None:
        raise NotImplementedError
