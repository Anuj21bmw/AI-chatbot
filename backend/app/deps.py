from fastapi import Depends, HTTPException, status

from app.auth import get_current_user
from app.models import User
from app.redis_client import check_rate_limit


async def rate_limit_dependency(user: User = Depends(get_current_user)) -> User:
    allowed = await check_rate_limit(str(user.id))
    if not allowed:
        raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail="Rate limit exceeded")
    return user
