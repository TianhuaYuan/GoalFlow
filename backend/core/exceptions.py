"""应用业务异常与全局 handler（错误分类见 core.error_types）。"""

from __future__ import annotations

import logging

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

logger = logging.getLogger(__name__)


class AppError(Exception):
    """业务异常基类：携带面向用户的 message + 可选的 error_code。"""

    def __init__(self, message: str, *, status_code: int = 400, error_code: str = "app_error") -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.error_code = error_code


class NotFoundError(AppError):
    def __init__(self, message: str = "资源不存在") -> None:
        super().__init__(message, status_code=404, error_code="not_found")


class LLMError(AppError):
    """LLM 调用失败（配置缺失 / 网络 / 超时），语义上允许重试或降级。"""

    def __init__(self, message: str, *, status_code: int = 502) -> None:
        super().__init__(message, status_code=status_code, error_code="llm_error")


def register_exception_handlers(app: FastAPI) -> None:
    """注册统一异常 handler，返回 {error, message, error_code} 结构。"""

    @app.exception_handler(AppError)
    async def _app_error_handler(request: Request, exc: AppError):
        return JSONResponse(
            status_code=exc.status_code,
            content={"error": True, "message": exc.message, "error_code": exc.error_code},
        )

    @app.exception_handler(Exception)
    async def _unhandled_handler(request: Request, exc: Exception):
        logger.error("Unhandled error on %s %s", request.method, request.url.path, exc_info=exc)
        return JSONResponse(
            status_code=500,
            content={"error": True, "message": "服务器内部错误", "error_code": "internal_error"},
        )
