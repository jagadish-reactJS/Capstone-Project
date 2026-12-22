import asyncio
import time
from collections.abc import Awaitable, Callable

from fastapi import Request, Response
from fastapi.responses import JSONResponse

from app.config import get_settings


class InMemoryRateLimiter:
    """
    Development-oriented fixed-window, per-process rate limiter.

    This is useful for the local capstone but is not a distributed production rate limiter.
    """

    def __init__(self) -> None:
        self._counters: dict[tuple[str, str], tuple[int, float]] = {}
        self._lock = asyncio.Lock()

    async def allow(self, key: str, limit: int, window_seconds: int = 60) -> tuple[bool, int]:
        now = time.monotonic()
        async with self._lock:
            count, reset_at = self._counters.get(key, (0, now + window_seconds))
            if now >= reset_at:
                count, reset_at = 0, now + window_seconds
            count += 1
            self._counters[key] = (count, reset_at)
            if len(self._counters) > 10000:
                expired = [item for item, (_, expiry) in self._counters.items() if expiry < now]
                for item in expired:
                    self._counters.pop(item, None)
            return count <= limit, max(0, int(reset_at - now))


rate_limiter = InMemoryRateLimiter()


async def rate_limit_middleware(
    request: Request,
    call_next: Callable[[Request], Awaitable[Response]],
) -> Response:
    settings = get_settings()
    if not settings.rate_limit_enabled or request.url.path.startswith("/health"):
        return await call_next(request)

    client_host = request.client.host if request.client is not None else "unknown"
    if request.url.path == "/auth/login":
        limit = settings.auth_rate_limit_requests_per_minute
        bucket = "auth"
    else:
        limit = settings.rate_limit_requests_per_minute
        bucket = "general"
    allowed, retry_after = await rate_limiter.allow(f"{bucket}:{client_host}", limit)
    if not allowed:
        return JSONResponse(
            status_code=429,
            content={"detail": "Rate limit exceeded; retry later"},
            headers={"Retry-After": str(max(1, retry_after))},
        )
    return await call_next(request)
