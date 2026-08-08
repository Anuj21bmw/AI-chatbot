import asyncio
import json
import logging
import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.db import AsyncSessionLocal, get_db
from app.deps import rate_limit_dependency
from app.gateway.anthropic_backend import AnthropicBackend
from app.gateway.router import ModelGateway
from app.history import build_prompt
from app.models import Conversation, Message, User, UsageLog
from app.schemas import ChatRequest

router = APIRouter(prefix="/chat", tags=["chat"])
logger = logging.getLogger("app.chat")
settings = get_settings()

_gateway_singleton: ModelGateway | None = None


def get_gateway() -> ModelGateway:
    global _gateway_singleton
    if _gateway_singleton is None:
        _gateway_singleton = ModelGateway()
    return _gateway_singleton


async def _persist_turn(
    conversation_id: uuid.UUID,
    user_id: uuid.UUID,
    user_content: str,
    next_seq: int,
    assistant_content: str,
    gateway: ModelGateway,
    new_summary: str | None,
    new_summary_covers_up_to: int | None,
) -> None:
    """Runs in a background task so persistence completes even if the client
    disconnects mid-stream — losing the assistant's reply and usage record on a
    dropped connection would silently corrupt cost tracking and conversation state."""
    async with AsyncSessionLocal() as db:
        db.add(Message(conversation_id=conversation_id, seq=next_seq, role="user", content=user_content))
        db.add(
            Message(conversation_id=conversation_id, seq=next_seq + 1, role="assistant", content=assistant_content)
        )

        usage = gateway.last_usage
        if usage is not None:
            cost = gateway.estimate_cost(usage)
            db.add(
                UsageLog(
                    user_id=user_id,
                    conversation_id=conversation_id,
                    backend=usage.backend,
                    model=usage.model,
                    input_tokens=usage.input_tokens,
                    output_tokens=usage.output_tokens,
                    latency_ms=usage.latency_ms,
                    estimated_cost_usd=cost,
                )
            )
            logger.info(
                "chat_turn_persisted",
                extra={
                    "conversation_id": str(conversation_id),
                    "user_id": str(user_id),
                    "backend": usage.backend,
                    "input_tokens": usage.input_tokens,
                    "output_tokens": usage.output_tokens,
                    "latency_ms": usage.latency_ms,
                    "estimated_cost_usd": cost,
                },
            )

        result = await db.execute(select(Conversation).where(Conversation.id == conversation_id))
        conversation = result.scalar_one_or_none()
        if conversation is not None:
            if new_summary is not None:
                conversation.summary = new_summary
                conversation.summary_covers_up_to = new_summary_covers_up_to
            if conversation.title == "New Conversation":
                conversation.title = user_content[:60]

        await db.commit()


@router.post("/{conversation_id}/stream")
async def stream_chat(
    conversation_id: uuid.UUID,
    payload: ChatRequest,
    user: User = Depends(rate_limit_dependency),
    db: AsyncSession = Depends(get_db),
    gateway: ModelGateway = Depends(get_gateway),
):
    result = await db.execute(
        select(Conversation).where(Conversation.id == conversation_id, Conversation.user_id == user.id)
    )
    conversation = result.scalar_one_or_none()
    if conversation is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found")

    msg_result = await db.execute(
        select(Message).where(Message.conversation_id == conversation_id).order_by(Message.seq)
    )
    history_messages = list(msg_result.scalars().all())
    next_seq = (history_messages[-1].seq + 1) if history_messages else 1

    pending_user_message = Message(
        conversation_id=conversation_id, seq=next_seq, role="user", content=payload.content
    )
    prompt_messages = history_messages + [pending_user_message]

    summarizer = AnthropicBackend() if settings.HISTORY_STRATEGY == "summarize" else None
    built = await build_prompt(conversation, prompt_messages, summarizer=summarizer)

    async def event_stream():
        assembled = ""
        try:
            async for delta in gateway.stream_chat(built.messages):
                assembled += delta
                yield f"data: {json.dumps({'delta': delta})}\n\n"
        except Exception as exc:
            logger.error("chat_stream_error", extra={"error": str(exc), "conversation_id": str(conversation_id)})
            yield f"data: {json.dumps({'error': 'The model backend failed to respond.'})}\n\n"
            yield "data: [DONE]\n\n"
            return

        yield "data: [DONE]\n\n"

        asyncio.create_task(
            _persist_turn(
                conversation_id=conversation_id,
                user_id=user.id,
                user_content=payload.content,
                next_seq=next_seq,
                assistant_content=assembled,
                gateway=gateway,
                new_summary=built.new_summary,
                new_summary_covers_up_to=built.new_summary_covers_up_to,
            )
        )

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
