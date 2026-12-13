"""Redis access with graceful degradation (NFR-AVL-04): every helper tolerates Redis being down."""
import json
import logging

import redis.asyncio as aioredis

from .config import get_settings

log = logging.getLogger("cache")
_client: aioredis.Redis | None = None
INDEX_VERSION_KEY = "sbl:index_version"


def get_redis() -> aioredis.Redis:
    global _client
    if _client is None:
        _client = aioredis.from_url(get_settings().redis_url, socket_timeout=1, socket_connect_timeout=1,
                                    decode_responses=True)
    return _client


async def close_redis():
    global _client
    if _client is not None:
        await _client.aclose()
        _client = None


async def cache_get(key: str):
    try:
        v = await get_redis().get(key)
        return json.loads(v) if v else None
    except Exception:
        return None


async def cache_set(key: str, value, ttl: int):
    try:
        await get_redis().set(key, json.dumps(value, ensure_ascii=False), ex=ttl)
    except Exception:
        log.warning("redis unavailable: cache write skipped")


async def get_index_version() -> int:
    try:
        return int(await get_redis().get(INDEX_VERSION_KEY) or 0)
    except Exception:
        return -1  # unknown: callers must not cache


async def bump_index_version() -> None:
    try:
        await get_redis().incr(INDEX_VERSION_KEY)
    except Exception:
        log.warning("redis unavailable: index version not bumped")


async def redis_ok() -> bool:
    try:
        return bool(await get_redis().ping())
    except Exception:
        return False
