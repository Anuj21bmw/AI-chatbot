from dataclasses import dataclass

from app.config import get_settings
from app.gateway.base import ModelBackend
from app.models import Conversation, Message
from app.tokenizer import count_message_tokens

settings = get_settings()

SUMMARIZATION_SYSTEM_PROMPT = (
    "You are compressing a conversation's earlier turns into a concise running "
    "summary for use as context in future turns. Preserve names, facts, decisions, "
    "and unresolved questions. Be terse. Output only the summary text."
)


@dataclass
class BuiltPrompt:
    messages: list[dict[str, str]]
    new_summary: str | None = None
    new_summary_covers_up_to: int | None = None


def _truncate_to_budget(messages: list[Message], budget: int) -> list[Message]:
    kept: list[Message] = []
    used = 0
    for message in reversed(messages):
        cost = count_message_tokens(message.role, message.content)
        if used + cost > budget and kept:
            break
        kept.append(message)
        used += cost
    kept.reverse()
    return kept


def build_prompt_truncate(messages: list[Message], budget: int) -> BuiltPrompt:
    kept = _truncate_to_budget(messages, budget)
    return BuiltPrompt(messages=[{"role": m.role, "content": m.content} for m in kept])


async def build_prompt_summarize(
    conversation: Conversation,
    messages: list[Message],
    budget: int,
    summarizer: ModelBackend,
) -> BuiltPrompt:
    total_tokens = sum(count_message_tokens(m.role, m.content) for m in messages)

    if total_tokens <= budget:
        result_messages = [{"role": m.role, "content": m.content} for m in messages]
        if conversation.summary:
            result_messages = [{"role": "system", "content": f"Conversation summary so far:\n{conversation.summary}"}] + result_messages
        return BuiltPrompt(messages=result_messages)

    recent = _truncate_to_budget(messages, budget)
    recent_ids = {m.id for m in recent}
    overflow = [m for m in messages if m.id not in recent_ids]

    new_summary = conversation.summary
    new_covers_up_to = conversation.summary_covers_up_to
    if overflow:
        already_summarized_seqs = set()
        if conversation.summary_covers_up_to is not None:
            already_summarized_seqs = {m.seq for m in messages if m.seq <= conversation.summary_covers_up_to}
        to_summarize = [m for m in overflow if m.seq not in already_summarized_seqs]

        if to_summarize:
            transcript = "\n".join(f"{m.role}: {m.content}" for m in to_summarize)
            prior_summary = conversation.summary or ""
            summarization_input = [
                {"role": "system", "content": SUMMARIZATION_SYSTEM_PROMPT},
                {
                    "role": "user",
                    "content": (
                        f"Prior summary:\n{prior_summary}\n\nNew messages to fold in:\n{transcript}\n\n"
                        "Produce the updated running summary."
                    ),
                },
            ]
            chunks: list[str] = []
            async for delta in summarizer.stream_chat(summarization_input):
                chunks.append(delta)
            new_summary = "".join(chunks).strip()
            new_covers_up_to = max(m.seq for m in to_summarize)

    result_messages: list[dict[str, str]] = []
    if new_summary:
        result_messages.append({"role": "system", "content": f"Conversation summary so far:\n{new_summary}"})
    result_messages.extend({"role": m.role, "content": m.content} for m in recent)

    return BuiltPrompt(messages=result_messages, new_summary=new_summary, new_summary_covers_up_to=new_covers_up_to)


async def build_prompt(
    conversation: Conversation,
    messages: list[Message],
    summarizer: ModelBackend | None = None,
    budget: int | None = None,
) -> BuiltPrompt:
    budget = budget if budget is not None else settings.CONTEXT_TOKEN_BUDGET

    if settings.HISTORY_STRATEGY == "summarize":
        if summarizer is None:
            raise ValueError("summarizer backend is required when HISTORY_STRATEGY=summarize")
        return await build_prompt_summarize(conversation, messages, budget, summarizer)
    else:
        
    return build_prompt_truncate(messages, budget)
