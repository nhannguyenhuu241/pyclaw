"""Retry with exponential backoff + jitter — mirrors Go's providers/retry.go."""
from __future__ import annotations

import asyncio
import random
from typing import Callable, TypeVar

T = TypeVar("T")

_RETRYABLE_STATUS = {429, 500, 502, 503, 504}


class RetryConfig:
    def __init__(
        self,
        max_attempts: int = 3,
        base_delay: float = 1.0,
        max_delay: float = 30.0,
        multiplier: float = 2.0,
    ):
        self.max_attempts = max_attempts
        self.base_delay = base_delay
        self.max_delay = max_delay
        self.multiplier = multiplier


DEFAULT_RETRY = RetryConfig()


async def retry_async(
    fn: Callable,
    cfg: RetryConfig = DEFAULT_RETRY,
    retryable_status: set[int] = _RETRYABLE_STATUS,
) -> T:
    """Retry an async callable with exponential backoff + jitter."""
    import httpx
    delay = cfg.base_delay
    last_exc = None

    for attempt in range(cfg.max_attempts):
        try:
            return await fn()
        except httpx.HTTPStatusError as exc:
            last_exc = exc
            if exc.response.status_code not in retryable_status:
                raise
        except (httpx.ConnectError, httpx.ReadTimeout, httpx.RemoteProtocolError) as exc:
            last_exc = exc

        if attempt < cfg.max_attempts - 1:
            jitter = random.uniform(0, delay * 0.25)
            await asyncio.sleep(min(delay + jitter, cfg.max_delay))
            delay = min(delay * cfg.multiplier, cfg.max_delay)

    raise last_exc
