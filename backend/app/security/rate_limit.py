"""Fixed-window rate limiting in Redis with in-process fallback (NFR-SEC-03, NFR-AVL-04)."""
import ipaddress
import time
from collections import defaultdict

from fastapi import Request

from ..core import metrics
from ..core.cache import get_redis
from ..core.config import get_settings
from ..core.errors import AppError

_local: dict[str, tuple[int, float]] = defaultdict(lambda: (0, 0.0))


def client_ip(request: Request) -> str:
    """Peer address; X-Forwarded-For is honoured only when the peer is a trusted proxy (anti-spoofing)."""
    peer = request.client.host if request.client else "unknown-peer"
    trusted = set(get_settings().trusted_proxies)
    if peer in trusted:
        xff = [p.strip() for p in request.headers.get("x-forwarded-for", "").split(",") if p.strip()]
        for hop in reversed(xff):
            if hop not in trusted:
                try:
                    return str(ipaddress.ip_address(hop))
                except ValueError:
                    break
    return peer


async def _hit(key: str, window: int) -> int:
    try:
        r = get_redis()
        pipe = r.pipeline()
        pipe.incr(key)
        pipe.expire(key, window, nx=True)
        count, _ = await pipe.execute()
        return int(count)
    except Exception:
        now = time.time()
        count, reset = _local[key]
        if now >= reset:
            count, reset = 0, now + window
        _local[key] = (count + 1, reset)
        return count + 1


async def enforce(request: Request, scope: str, limits: list[tuple[int, int]]) -> None:
    """limits: [(max_requests, window_seconds), ...]"""
    ip = client_ip(request)
    for limit, window in limits:
        bucket = int(time.time() // window)
        n = await _hit(f"sbl:rl:{scope}:{ip}:{window}:{bucket}", window)
        if n > limit:
            metrics.RATE_LIMITED.labels(scope).inc()
            retry = window - int(time.time()) % window
            raise AppError(429, "rate_limited", "Too many requests. Please try again later.",
                           headers={"Retry-After": str(retry)})


async def chat_limit(request: Request):
    s = get_settings()
    await enforce(request, "chat", [(s.chat_rate_per_minute, 60), (s.chat_rate_per_day, 86400)])


async def public_limit(request: Request):
    await enforce(request, "public", [(120, 60)])


async def login_limit(request: Request):
    await enforce(request, "login", [(get_settings().login_rate_per_minute, 60)])
