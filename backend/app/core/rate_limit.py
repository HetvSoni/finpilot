"""Small in-memory sliding-window rate limiter (sufficient for a single local
process; no external service required)."""
from __future__ import annotations

import threading
import time
from collections import defaultdict, deque

from fastapi import HTTPException, Request, status

_lock = threading.Lock()
_hits: dict[str, deque[float]] = defaultdict(deque)


def _client_ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"


def rate_limit(bucket: str, per_minute_getter):
    """Return a FastAPI dependency limiting calls per client IP."""

    def dependency(request: Request) -> None:
        limit = per_minute_getter()
        if limit <= 0:
            return
        key = f"{bucket}:{_client_ip(request)}"
        now = time.monotonic()
        with _lock:
            window = _hits[key]
            while window and now - window[0] > 60:
                window.popleft()
            if len(window) >= limit:
                retry = int(60 - (now - window[0])) + 1
                raise HTTPException(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    detail="Too many requests. Please wait a moment and try again.",
                    headers={"Retry-After": str(retry)},
                )
            window.append(now)

    return dependency


def reset_rate_limits() -> None:
    with _lock:
        _hits.clear()
