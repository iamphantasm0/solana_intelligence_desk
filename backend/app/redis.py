from functools import lru_cache

from redis.asyncio import Redis

from app.config import get_settings


@lru_cache
def _client() -> Redis:
    return Redis.from_url(get_settings().REDIS_URL)


async def get_redis() -> Redis:
    return _client()


async def close_redis() -> None:
    if _client.cache_info().currsize:
        await _client().aclose()
        _client.cache_clear()
