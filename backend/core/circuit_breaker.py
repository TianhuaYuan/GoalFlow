"""熔断器（复制自 ai-resume-analyzer，三态 CLOSED/OPEN/HALF_OPEN）。

按外部依赖实例化（如 LLM provider 独立熔断器），避免一个服务故障拖垮所有调用。
- OPEN 时快速失败，不执行实际调用
- 客户端断连（CancelledError）不计入失败
- HALF_OPEN 只允许有限试探调用
"""

from __future__ import annotations

import asyncio
import logging
import time
from collections.abc import Callable
from typing import TypeVar

logger = logging.getLogger(__name__)

T = TypeVar("T")


class CircuitBreakerOpenError(Exception):
    """熔断器处于 OPEN 或 HALF_OPEN（配额已满）状态时抛出。"""


class CircuitBreaker:
    """异步熔断器。"""

    CLOSED = "closed"
    OPEN = "open"
    HALF_OPEN = "half_open"

    def __init__(
        self,
        name: str,
        failure_threshold: int = 5,
        recovery_timeout: float = 30.0,
        half_open_max_calls: int = 1,
    ) -> None:
        self.name = name
        self.failure_threshold = failure_threshold
        self.recovery_timeout = recovery_timeout
        self.half_open_max_calls = half_open_max_calls

        self.state = self.CLOSED
        self.failure_count = 0
        self.last_failure_time: float | None = None
        self._half_open_calls = 0
        self._lock = asyncio.Lock()

    async def check(self) -> None:
        """OPEN 时抛 CircuitBreakerOpenError；HALF_OPEN 超配额也抛。"""
        async with self._lock:
            now = time.time()
            if self.state == self.OPEN:
                if self.last_failure_time and (now - self.last_failure_time) >= self.recovery_timeout:
                    self.state = self.HALF_OPEN
                    self._half_open_calls = 0
                    logger.info("Breaker %s: OPEN -> HALF_OPEN", self.name)
                else:
                    raise CircuitBreakerOpenError(f"Circuit breaker '{self.name}' is OPEN")
            if self.state == self.HALF_OPEN:
                if self._half_open_calls >= self.half_open_max_calls:
                    raise CircuitBreakerOpenError(
                        f"Circuit breaker '{self.name}' is HALF_OPEN (max calls reached)"
                    )
                self._half_open_calls += 1

    async def report_success(self) -> None:
        async with self._lock:
            if self.state == self.HALF_OPEN:
                self.state = self.CLOSED
                self.failure_count = 0
                self._half_open_calls = 0
                logger.info("Breaker %s: HALF_OPEN -> CLOSED", self.name)
            elif self.state == self.CLOSED:
                self.failure_count = 0

    async def report_failure(self) -> None:
        async with self._lock:
            self.failure_count += 1
            self.last_failure_time = time.time()
            if self.state == self.HALF_OPEN:
                self.state = self.OPEN
                logger.warning("Breaker %s: HALF_OPEN -> OPEN", self.name)
            elif self.state == self.CLOSED and self.failure_count >= self.failure_threshold:
                self.state = self.OPEN
                logger.warning(
                    "Breaker %s: CLOSED -> OPEN (failures=%d/%d)",
                    self.name, self.failure_count, self.failure_threshold,
                )
