"""错误分类（精简自 ai-resume-analyzer，供 with_retry 决策）。

分类优先级：编程错误 > 超时 > 限流 > 认证 > 网络 > 兜底。
本地应用无 404/鉴权场景，保留常用类别。
"""

from __future__ import annotations

import asyncio
from enum import Enum

from openai import (
    APIConnectionError,
    APITimeoutError,
    AuthenticationError,
    RateLimitError,
)


class ErrorCategory(str, Enum):
    RATE_LIMIT = "rate_limit"
    TIMEOUT = "timeout"
    NON_RETRYABLE = "non_retryable"
    AUTH = "auth"
    NETWORK = "network"
    UNKNOWN = "unknown"


_NON_RETRYABLE_TYPES = (
    TypeError,
    ValueError,
    AttributeError,
    KeyError,
    IndexError,
    AssertionError,
    NotImplementedError,
)


def classify_error(err: Exception) -> ErrorCategory:
    """按异常类型返回重试决策分类。"""
    if isinstance(err, _NON_RETRYABLE_TYPES):
        return ErrorCategory.NON_RETRYABLE
    if isinstance(err, (asyncio.TimeoutError, TimeoutError, APITimeoutError)):
        return ErrorCategory.TIMEOUT
    if isinstance(err, RateLimitError):
        return ErrorCategory.RATE_LIMIT
    if isinstance(err, AuthenticationError):
        return ErrorCategory.AUTH
    if isinstance(err, APIConnectionError):
        return ErrorCategory.NETWORK

    # httpx 传输层错误 → 网络类
    import httpx

    if isinstance(
        err,
        (httpx.ConnectError, httpx.ReadError, httpx.WriteError, httpx.PoolTimeout, httpx.RemoteProtocolError),
    ):
        return ErrorCategory.NETWORK

    return ErrorCategory.UNKNOWN
