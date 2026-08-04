"""SQLAlchemy 异步引擎 —— SQLite + WAL + 外键。

参考 ai-resume-analyzer/backend/core/database.py 的组织方式，
按 Cortex 本地单机场景精简：单引擎、WAL 提升并发读写，外键默认开启。
"""

from __future__ import annotations

from sqlalchemy import event, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase

from core.config import settings

engine = create_async_engine(
    settings.database_url,
    echo=False,
    connect_args={"timeout": 30},
)


@event.listens_for(engine.sync_engine, "connect")
def _set_sqlite_pragma(dbapi_conn, _record):
    """每个 SQLite 连接启用 WAL（并发读写）与外键约束（默认关闭）。"""
    cursor = dbapi_conn.cursor()
    cursor.execute("PRAGMA journal_mode=WAL")
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.close()


AsyncSessionLocal = async_sessionmaker(
    engine,
    class_=AsyncSession,
    expire_on_commit=False,
)


class Base(DeclarativeBase):
    pass


async def get_db():
    """FastAPI 依赖：每个请求拿一个 session，用完归还连接池。"""
    async with AsyncSessionLocal() as session:
        yield session


async def init_db() -> None:
    """启动期验证数据库连通（表结构由各里程碑模型建好后 create_all）。"""
    async with engine.begin() as conn:
        await conn.execute(text("SELECT 1"))
