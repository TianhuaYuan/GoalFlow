"""SQLAlchemy 异步引擎 —— SQLite + WAL + 外键。

参考 ai-resume-analyzer/backend/core/database.py 的组织方式，
按 Cortex 本地单机场景精简：单引擎、WAL 提升并发读写，外键默认开启。
"""

from __future__ import annotations

from sqlalchemy import event, text
from sqlalchemy.orm import with_loader_criteria
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase

from core.config import settings
from core.actor import current_workspace_id
from core.workspace import WorkspaceScopedMixin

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


@event.listens_for(AsyncSession.sync_session_class, "do_orm_execute")
def _scope_workspace_queries(execute_state):
    if not execute_state.is_select:
        return
    workspace_id = current_workspace_id.get()
    execute_state.statement = execute_state.statement.options(
        with_loader_criteria(
            WorkspaceScopedMixin,
            lambda cls: cls.workspace_id == workspace_id,
            include_aliases=True,
            track_closure_variables=False,
        )
    )


@event.listens_for(AsyncSession.sync_session_class, "before_flush")
def _scope_workspace_writes(session, _flush_context, _instances):
    workspace_id = current_workspace_id.get()
    for instance in session.new:
        if isinstance(instance, WorkspaceScopedMixin) and not getattr(instance, "workspace_id", None):
            instance.workspace_id = workspace_id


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
