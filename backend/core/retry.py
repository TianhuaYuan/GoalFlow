"""指数退避重试（Full Jitter + 错误分类），精简自 ai-resume-analyzer。

- 编程错误 / 认证失败直接抛，不重试
- 限流翻倍退避 + 多重试；超时缩短退避 + 少重试；网络错误正常重试
- 支持同步/异步 callable
"""

from __future__ import annotations

import asyncio
import inspect
import logging
import random
from collections.abc import Callable
from typing import Any, TypeVar

from core.error_types import ErrorCategory, classify_error

logger = logging.getLogger(__name__)

T = TypeVar("T")

DEFAULT_MAX_CAP = 60.0

_CATEGORY_MAX_RETRIES: dict[ErrorCategory, int] = {
    ErrorCategory.RATE_LIMIT: 5,
    ErrorCategory.TIMEOUT: 1,
    ErrorCategory.NETWORK: 3,
    ErrorCategory.UNKNOWN: 3,
    ErrorCategory.NON_RETRYABLE: 0,
    ErrorCategory.AUTH: 0,
}

_CATEGORY_BACKOFF_MULTIPLIER: dict[ErrorCategory, float] = {
    ErrorCategory.RATE_LIMIT: 2.0,
    ErrorCategory.TIMEOUT: 0.5,
    ErrorCategory.NETWORK: 1.0,
    ErrorCategory.UNKNOWN: 1.0,
}


class RetryBudget:
    """不可变重试配置对象（stateless，可跨协程共享）。"""

    def __init__(
        self,
        max_retries: int = 3,
        base_delay: float = 1.0,
        timeout: float | None = None,
        max_cap: float = DEFAULT_MAX_CAP,
    ) -> None:
        self.max_retries = max_retries
        self.base_delay = base_delay
        self.timeout = timeout
        self.max_cap = max_cap

    def delay_for(self, attempt: int) -> float:
        """Full Jitter：在 [0, base*2^attempt] 均匀随机，封顶 max_cap。"""
        upper = min(self.base_delay * (2**attempt), self.max_cap)
        return random.uniform(0, upper)


async def with_retry(
    fn: Callable[..., Any],
    *args,
    max_retries: int = 3,
    base_delay: float = 1.0,
    fallback: T | None = None,
    budget: RetryBudget | None = None,
    breaker: Any | None = None,
    **kwargs: Any,
) -> T:
    """带错误分类的指数退避重试 + 可选熔断器；重试耗尽后返回 fallback 或抛异常。"""
    if budget is not None:
        max_retries = budget.max_retries
        base_delay = budget.base_delay

    # 熔断器前置检查（OPEN 时直接失败，不重试）
    if breaker is not None:
        await breaker.check()

    last_error: Exception | None = None
    is_async_fn = inspect.iscoroutinefunction(fn)

    for attempt in range(max_retries + 1):
        try:
            if is_async_fn:
                if budget is not None and budget.timeout is not None:
                    result = await asyncio.wait_for(fn(*args, **kwargs), timeout=budget.timeout)
                else:
                    result = await fn(*args, **kwargs)
            else:
                result = fn(*args, **kwargs)
            if breaker is not None:
                await breaker.report_success()
            return result  # type: ignore[return-value]

        except asyncio.CancelledError:
            raise
        except Exception as e:
            last_error = e
            category = classify_error(e)

            if category in (ErrorCategory.NON_RETRYABLE, ErrorCategory.AUTH):
                logger.warning("category=%s not retryable, stopping (attempt=%d): %s", category.value, attempt, e)
                break

            cat_max = _CATEGORY_MAX_RETRIES.get(category, max_retries)
            if attempt >= cat_max:
                logger.error("category=%s retries exhausted (attempt=%d): %s", category.value, attempt, e)
                break

            if budget is not None:
                raw_delay = budget.delay_for(attempt)
            else:
                upper = min(base_delay * (2**attempt), DEFAULT_MAX_CAP)
                raw_delay = random.uniform(0, upper)
            multiplier = _CATEGORY_BACKOFF_MULTIPLIER.get(category, 1.0)
            delay = min(raw_delay * multiplier, DEFAULT_MAX_CAP)

            logger.warning("retry %d/%d (cat=%s) after %.2fs: %s", attempt + 1, max_retries, category.value, delay, e)
            await asyncio.sleep(delay)

    if breaker is not None:
        await breaker.report_failure()

    if fallback is not None:
        return fallback
    raise last_error  # type: ignore[misc]
