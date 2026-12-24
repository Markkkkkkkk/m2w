#!/usr/bin/python3
# -*- coding: utf-8 -*-
"""Rate limiter for WordPress REST API requests."""

import asyncio
from typing import Optional
import httpx


_RETRYABLE_STATUS_MARKERS = (
    "HTTP 429",
    "HTTP 502",
    "HTTP 503",
    "HTTP 504",
    "HTTP 521",
    "HTTP 522",
    "HTTP 524",
)


def is_retryable_error(exc: Exception) -> bool:
    """Return True if the exception represents a transient network, 429, or 5xx/Cloudflare error."""
    if isinstance(exc, (httpx.TimeoutException, httpx.RequestError)):
        return True
    if isinstance(exc, RuntimeError):
        msg = str(exc)
        return any(marker in msg for marker in _RETRYABLE_STATUS_MARKERS)
    return False


class RateLimiter:
    """
    速率限制器，支持固定延迟、批次处理和 429/5xx 指数退避。
    """

    def __init__(
        self,
        request_delay: float = 0.8,
        batch_size: int = 10,
        batch_delay: float = 3.0,
        max_429_retries: int = 5,
        initial_backoff: float = 2.0,
        backoff_multiplier: float = 2.0,
        verbose: bool = True,
    ):
        self.request_delay = request_delay
        self.batch_size = batch_size
        self.batch_delay = batch_delay
        self.max_429_retries = max_429_retries
        self.initial_backoff = initial_backoff
        self.backoff_multiplier = backoff_multiplier
        self.verbose = verbose

    async def wait_before_request(self, batch_position: int) -> None:
        """在发送请求前等待适当的时间（首个请求不等待）。"""
        if batch_position > 0 and self.request_delay > 0:
            if self.verbose:
                print(f"  Waiting {self.request_delay}s before next request...")
            await asyncio.sleep(self.request_delay)

    async def handle_retry(self, retry_count: int, reason: str = "HTTP 429") -> bool:
        """处理可重试错误，使用指数退避策略。"""
        if retry_count > self.max_429_retries:
            return False

        backoff_time = self.initial_backoff * (
            self.backoff_multiplier ** (retry_count - 1)
        )
        if self.verbose:
            print(
                f"  {reason} detected. Retrying ({retry_count}/{self.max_429_retries}) "
                f"after {backoff_time}s backoff..."
            )
        await asyncio.sleep(backoff_time)
        return True

    async def handle_429(self, retry_count: int) -> bool:
        """Backward-compatible alias for handle_retry."""
        return await self.handle_retry(retry_count, reason="HTTP 429")

    def is_batch_boundary(self, position: int, batch_size: Optional[int] = None) -> bool:
        size = batch_size or self.batch_size
        return position > 0 and position % size == 0
