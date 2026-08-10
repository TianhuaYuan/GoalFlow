"""健康检查：验证后端进程与数据库连通性。"""

from __future__ import annotations

from fastapi import APIRouter
from sqlalchemy import text

from core.database import engine
from core.config import settings

router = APIRouter()


@router.get("/health")
async def health():
    async with engine.connect() as conn:
        await conn.execute(text("SELECT 1"))
    return {"status": "ok", "app": "Cortex", "environment": settings.app_env}
