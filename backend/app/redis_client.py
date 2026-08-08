import time

import redis.asyncio as redis

from app.config import get_settings

settings = get_settings()

_redis_client: redis.Redis | None = None


def get_redis() -> redis.Redis:
    global _redis_client
    if _redis_client is None:
        _redis_client = redis.from_url(settings.REDIS_URL, decode_responses=True)
    return _redis_client


async def close_redis() -> None:
    global _redis_client
    if _redis_client is not None:
        await _redis_client.aclose()
        _redis_client = None


_RATE_LIMIT_LUA = """
local key = KEYS[1]
local window = tonumber(ARGV[1])
local limit = tonumber(ARGV[2])
local now = tonumber(ARGV[3])
local clear_before = now - window
redis.call('ZREMRANGEBYSCORE', key, 0, clear_before)
local count = redis.call('ZCARD', key)
if count >= limit then
    return 0
end
redis.call('ZADD', key, now, now .. '-' .. math.random())
redis.call('EXPIRE', key, window)
return 1
"""


async def check_rate_limit(user_id: str, limit: int | None = None, window_seconds: int = 60) -> bool:
    client = get_redis()
    limit = limit if limit is not None else settings.RATE_LIMIT_REQUESTS_PER_MINUTE
    key = f"ratelimit:{user_id}"
    now = time.time()
    try:
        allowed = await client.eval(_RATE_LIMIT_LUA, 1, key, window_seconds, limit, now)
        return bool(allowed)
    except Exception:
        # Redis being unavailable should degrade to allowing requests, not take down chat.
        return True
