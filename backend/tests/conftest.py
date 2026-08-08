import os
import uuid
from collections.abc import AsyncIterator
from datetime import datetime, timezone

os.environ.setdefault("DATABASE_URL", "sqlite+aiosqlite:///:memory:")
os.environ.setdefault("ANTHROPIC_API_KEY", "test-key")
os.environ.setdefault("JWT_SECRET", "test-secret")

import pytest
import pytest_asyncio
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.db import Base
from app.models import Conversation, Message


@pytest_asyncio.fixture
async def db_session() -> AsyncIterator[AsyncSession]:
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", future=True)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    session_factory = async_sessionmaker(bind=engine, expire_on_commit=False, class_=AsyncSession)
    async with session_factory() as session:
        yield session

    await engine.dispose()


def make_message(conversation_id: uuid.UUID, seq: int, role: str, content: str) -> Message:
    return Message(
        id=uuid.uuid4(),
        conversation_id=conversation_id,
        seq=seq,
        role=role,
        content=content,
        created_at=datetime.now(timezone.utc),
    )


def make_conversation(user_id: uuid.UUID | None = None) -> Conversation:
    return Conversation(
        id=uuid.uuid4(),
        user_id=user_id or uuid.uuid4(),
        title="Test Conversation",
        summary=None,
        summary_covers_up_to=None,
        created_at=datetime.now(timezone.utc),
        updated_at=datetime.now(timezone.utc),
    )
