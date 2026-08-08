import uuid

import pytest

from app.gateway.base import ChatUsage, ModelBackend
from app.history import build_prompt, build_prompt_summarize, build_prompt_truncate
from tests.conftest import make_conversation, make_message


class FakeSummarizerBackend(ModelBackend):
    name = "fake-summarizer"

    def __init__(self, summary_text: str = "Summary of earlier turns."):
        self._summary_text = summary_text
        self._last_usage: ChatUsage | None = None

    @property
    def last_usage(self):
        return self._last_usage

    async def stream_chat(self, messages):
        self._last_usage = ChatUsage(backend=self.name, model="fake", input_tokens=10, output_tokens=5, latency_ms=1)
        for chunk in self._summary_text.split(" "):
            yield chunk + " "


def test_truncate_keeps_most_recent_messages_within_budget():
    conv_id = uuid.uuid4()
    messages = [make_message(conv_id, i, "user" if i % 2 == 0 else "assistant", "word " * 50) for i in range(20)]

    result = build_prompt_truncate(messages, budget=200)

    assert len(result.messages) < len(messages)
    kept_content = {m["content"] for m in result.messages}
    assert messages[-1].content in kept_content


def test_truncate_always_keeps_at_least_one_message_even_over_budget():
    conv_id = uuid.uuid4()
    huge_message = make_message(conv_id, 0, "user", "word " * 10000)

    result = build_prompt_truncate([huge_message], budget=10)

    assert len(result.messages) == 1


def test_truncate_returns_all_messages_when_under_budget():
    conv_id = uuid.uuid4()
    messages = [make_message(conv_id, i, "user", "hi") for i in range(3)]

    result = build_prompt_truncate(messages, budget=6000)

    assert len(result.messages) == 3


@pytest.mark.asyncio
async def test_summarize_returns_all_messages_when_under_budget_no_summary_call():
    conversation = make_conversation()
    messages = [make_message(conversation.id, i, "user", "hi") for i in range(3)]
    summarizer = FakeSummarizerBackend()

    result = await build_prompt_summarize(conversation, messages, budget=6000, summarizer=summarizer)

    assert len(result.messages) == 3
    assert result.new_summary is None
    assert summarizer.last_usage is None


@pytest.mark.asyncio
async def test_summarize_compresses_overflow_and_calls_summarizer():
    conversation = make_conversation()
    messages = [make_message(conversation.id, i, "user" if i % 2 == 0 else "assistant", "word " * 100) for i in range(20)]
    summarizer = FakeSummarizerBackend(summary_text="Compressed summary content")

    result = await build_prompt_summarize(conversation, messages, budget=300, summarizer=summarizer)

    assert result.new_summary is not None
    assert "Compressed summary content" in result.new_summary
    assert result.new_summary_covers_up_to is not None
    assert result.messages[0]["role"] == "system"
    assert "Compressed summary content" in result.messages[0]["content"]
    assert summarizer.last_usage is not None


@pytest.mark.asyncio
async def test_summarize_does_not_resummarize_already_covered_messages():
    conversation = make_conversation()
    conversation.summary = "Existing summary"
    conversation.summary_covers_up_to = 5

    messages = [make_message(conversation.id, i, "user" if i % 2 == 0 else "assistant", "word " * 100) for i in range(20)]
    summarizer = FakeSummarizerBackend(summary_text="Updated summary")

    result = await build_prompt_summarize(conversation, messages, budget=300, summarizer=summarizer)

    assert result.new_summary_covers_up_to >= 5


@pytest.mark.asyncio
async def test_build_prompt_dispatches_to_truncate_strategy(monkeypatch):
    from app import history as history_module

    monkeypatch.setattr(history_module.settings, "HISTORY_STRATEGY", "truncate")
    conversation = make_conversation()
    messages = [make_message(conversation.id, i, "user", "hi") for i in range(3)]

    result = await build_prompt(conversation, messages)

    assert len(result.messages) == 3


@pytest.mark.asyncio
async def test_build_prompt_summarize_requires_summarizer(monkeypatch):
    from app import history as history_module

    monkeypatch.setattr(history_module.settings, "HISTORY_STRATEGY", "summarize")
    conversation = make_conversation()
    messages = [make_message(conversation.id, 0, "user", "hi")]

    with pytest.raises(ValueError):
        await build_prompt(conversation, messages, summarizer=None)
