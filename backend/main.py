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

from core.config import settings
from core.database import Base, engine
from core.exceptions import register_exception_handlers
from core.migrations import ensure_schema
from routers import agent, assessment, auth, blindspots, conversations, export, feynman, health, interview, jobs, learning, learning_loop, llm, mastery, materials, notes, onboarding, plans, policies, profile, quiz, reports, revision, skills, stats, targets, tasks, usage
from core.middleware import ActorMiddleware, SecurityHeadersMiddleware

# 导入全部模型，保证 Base.metadata 完整（create_all 建表）
import models  # noqa: F401

logging.basicConfig(level=settings.log_level.upper(), format="%(asctime)s %(levelname)s %(name)s %(message)s")
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings.ensure_dirs()
    from core.database import init_db

    await init_db()
    # 建表只负责新表；字段演进由版本化 migration runner 负责。
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
        schema_version = await ensure_schema(conn) if settings.database_url.startswith("sqlite") else 0
    if settings.app_env == "desktop":
        from core.bootstrap import ensure_local_owner

        await ensure_local_owner()
    logger.info("database schema version=%s", schema_version)
    from services.agent.runner import recover_stale_runs
    from services.capability.runtime import recover_stale_jobs

    recovered = await recover_stale_runs()
    if recovered:
        logger.warning("marked %s stale AgentRun records recoverable", recovered)
    recovered_jobs = await recover_stale_jobs()
    if recovered_jobs:
        logger.warning("marked %s stale capability jobs recoverable", recovered_jobs)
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
app.add_middleware(ActorMiddleware)
app.add_middleware(SecurityHeadersMiddleware)

register_exception_handlers(app)

app.include_router(health.router, prefix="/api", tags=["health"])
app.include_router(auth.router, prefix="/api", tags=["auth"])
app.include_router(assessment.router, prefix="/api", tags=["assessment"])
app.include_router(interview.router, prefix="/api", tags=["interview"])
app.include_router(jobs.router, prefix="/api", tags=["jobs"])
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
app.include_router(learning_loop.router, prefix="/api", tags=["learning-loop"])
app.include_router(learning.router, prefix="/api", tags=["learning"])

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
