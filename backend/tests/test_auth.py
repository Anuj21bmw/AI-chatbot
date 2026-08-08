import uuid

import pytest
from fastapi import HTTPException

from app.auth import (
    create_access_token,
    create_refresh_token,
    decode_token,
    get_current_user,
    hash_password,
    verify_password,
)
from app.models import User
from fastapi.security import HTTPAuthorizationCredentials


def test_password_hash_and_verify_roundtrip():
    hashed = hash_password("correct-horse-battery-staple")
    assert hashed != "correct-horse-battery-staple"
    assert verify_password("correct-horse-battery-staple", hashed)
    assert not verify_password("wrong-password", hashed)


def test_access_token_roundtrip():
    user_id = uuid.uuid4()
    token = create_access_token(user_id)
    subject = decode_token(token, expected_type="access")
    assert subject == str(user_id)


def test_refresh_token_roundtrip():
    user_id = uuid.uuid4()
    token = create_refresh_token(user_id)
    subject = decode_token(token, expected_type="refresh")
    assert subject == str(user_id)


def test_access_token_rejected_as_refresh():
    user_id = uuid.uuid4()
    token = create_access_token(user_id)
    with pytest.raises(HTTPException) as exc_info:
        decode_token(token, expected_type="refresh")
    assert exc_info.value.status_code == 401


def test_invalid_token_raises_401():
    with pytest.raises(HTTPException) as exc_info:
        decode_token("not-a-real-token", expected_type="access")
    assert exc_info.value.status_code == 401


@pytest.mark.asyncio
async def test_get_current_user_returns_user_for_valid_token(db_session):
    user = User(id=uuid.uuid4(), email="test@example.com", hashed_password=hash_password("password123"))
    db_session.add(user)
    await db_session.commit()

    token = create_access_token(user.id)
    credentials = HTTPAuthorizationCredentials(scheme="Bearer", credentials=token)

    result = await get_current_user(credentials=credentials, db=db_session)

    assert result.id == user.id
    assert result.email == "test@example.com"


@pytest.mark.asyncio
async def test_get_current_user_rejects_missing_credentials(db_session):
    with pytest.raises(HTTPException) as exc_info:
        await get_current_user(credentials=None, db=db_session)
    assert exc_info.value.status_code == 401


@pytest.mark.asyncio
async def test_get_current_user_rejects_unknown_user(db_session):
    token = create_access_token(uuid.uuid4())
    credentials = HTTPAuthorizationCredentials(scheme="Bearer", credentials=token)

    with pytest.raises(HTTPException) as exc_info:
        await get_current_user(credentials=credentials, db=db_session)
    assert exc_info.value.status_code == 401
