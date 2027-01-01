"""Lightweight sliding-window in-memory rate limiter for auth and public endpoints."""
from collections import defaultdict, deque
import time

from fastapi import HTTPException, Request, status

from config import get_settings

_BUCKETS: dict[str, deque[float]] = defaultdict(deque)


def rate_limit(max_requests: int, window_seconds: int = 60, scope: str = "default"):
    """FastAPI dependency enforcing per-IP sliding-window rate limits (bypassed in test env)."""

    async def _dependency(request: Request) -> None:
        if get_settings().environment == "test":
            return

        forwarded = request.headers.get("x-forwarded-for")
        client_ip = (
            forwarded.split(",")[0].strip()
            if forwarded
            else (request.client.host if request.client else "unknown")
        )
        key = f"{scope}:{client_ip}"
        now = time.monotonic()
        cutoff = now - window_seconds

        bucket = _BUCKETS[key]
        while bucket and bucket[0] < cutoff:
            bucket.popleft()

        if len(bucket) >= max_requests:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Çok fazla istek gönderildi. Lütfen kısa bir süre sonra tekrar deneyin.",
            )

        bucket.append(now)

    return _dependency
