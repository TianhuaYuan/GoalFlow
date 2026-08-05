"""Cortex FastAPI 应用入口。

本地单用户：无认证、无 JWT。lifespan 里初始化本地数据目录与数据库连接。
"""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from sqlalchemy import text

from core.config import settings
from core.database import Base, engine
from core.exceptions import register_exception_handlers
from routers import agent, blindspots, conversations, export, feynman, health, llm, mastery, materials, notes, onboarding, plans, policies, profile, quiz, reports, revision, skills, stats, targets, tasks, usage

# 导入全部模型，保证 Base.metadata 完整（create_all 建表）
import models  # noqa: F401

logging.basicConfig(level=settings.log_level.upper(), format="%(asctime)s %(levelname)s %(name)s %(message)s")
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings.ensure_dirs()
    from core.database import init_db

    await init_db()
    # 本地应用：启动期直接建表（迁移策略后续里程碑再引入）
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
        # 幂等迁移：create_all 不会修改已存在的表，BKT 参数列需手动补列。
        # PRAGMA table_info 查缺列，缺哪个补哪个，重复启动安全（无迁移框架）。
        _bkt_cols = ("p_learn", "p_forget", "p_slip", "p_guess")
        _existing = {row[1] for row in (await conn.execute(text("PRAGMA table_info(skill_topics)"))).fetchall()}
        for _col in _bkt_cols:
            if _col not in _existing:
                await conn.execute(text(f"ALTER TABLE skill_topics ADD COLUMN {_col} FLOAT"))
        # usage_records 幂等迁移（usage 去重 + 按模型明细）：缺列补列，唯一索引名对齐模型 __table_args__。
        # provider/model 列支撑 /api/usage/summary 的 by_model 分组（lobe-chat UsageCounter byModel）。
        _existing = {row[1] for row in (await conn.execute(text("PRAGMA table_info(usage_records)"))).fetchall()}
        for _col, _typ in (("request_id", "VARCHAR(64)"), ("provider", "VARCHAR(32)"), ("model", "VARCHAR(128)")):
            if _col not in _existing:
                await conn.execute(text(f"ALTER TABLE usage_records ADD COLUMN {_col} {_typ}"))
        await conn.execute(
            text("CREATE UNIQUE INDEX IF NOT EXISTS uq_usage_records_request_id ON usage_records (request_id)")
        )
        # targets 幂等迁移：验收标准列（目标管理补全）。缺列补列，重复启动安全（无迁移框架）。
        _existing = {row[1] for row in (await conn.execute(text("PRAGMA table_info(targets)"))).fetchall()}
        if "acceptance_criteria" not in _existing:
            await conn.execute(text("ALTER TABLE targets ADD COLUMN acceptance_criteria TEXT"))
    logger.info("Cortex 启动：data_dir=%s", settings.data_dir)
    yield
    from services.agent.checkpointer import close_checkpointer

    await close_checkpointer()
    await engine.dispose()


app = FastAPI(
    title=settings.app_name,
    version="0.1.0",
    description="本地 AI 学习规划工具（数据主权 + 认知模式学习 MRI + 学习飞轮）",
    lifespan=lifespan,
)

origins = [o.strip() for o in settings.cors_origins.split(",") if o.strip()]
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

register_exception_handlers(app)

app.include_router(health.router, prefix="/api", tags=["health"])
app.include_router(llm.router, prefix="/api", tags=["llm"])
app.include_router(conversations.router, prefix="/api", tags=["conversations"])
app.include_router(onboarding.router, prefix="/api", tags=["onboarding"])
app.include_router(profile.router, prefix="/api", tags=["profile"])
app.include_router(targets.router, prefix="/api", tags=["targets"])
app.include_router(plans.router, prefix="/api", tags=["plans"])
app.include_router(tasks.router, prefix="/api", tags=["tasks"])
app.include_router(quiz.router, prefix="/api", tags=["quiz"])
app.include_router(mastery.router, prefix="/api", tags=["mastery"])
app.include_router(materials.router, prefix="/api", tags=["materials"])
app.include_router(blindspots.router, prefix="/api", tags=["blindspots"])
app.include_router(revision.router, prefix="/api", tags=["revision"])
app.include_router(feynman.router, prefix="/api", tags=["feynman"])
app.include_router(skills.router, prefix="/api", tags=["skills"])
app.include_router(export.router, prefix="/api", tags=["export"])
app.include_router(reports.router, prefix="/api", tags=["reports"])
app.include_router(policies.router, prefix="/api", tags=["policies"])
app.include_router(notes.router, prefix="/api", tags=["notes"])
app.include_router(stats.router, prefix="/api", tags=["stats"])
app.include_router(usage.router, prefix="/api", tags=["usage"])
app.include_router(agent.router, prefix="/api", tags=["agent"])

# 生产/打包模式：FastAPI 同时 serve 前端静态资源（须在 API 路由之后挂载）
for _cand in (
    Path(__file__).parent.parent / "frontend" / "dist",  # 开发目录
    Path(__file__).parent / "static",  # PyInstaller 打包后随附资源
):
    if _cand.is_dir():
        app.mount("/", StaticFiles(directory=str(_cand), html=True), name="frontend")
        break


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("main:app", host=settings.host, port=settings.port, reload=True)
