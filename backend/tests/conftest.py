"""测试夹具：数据目录隔离到临时目录，保证不污染真实 %APPDATA%/CareerCoach。

CORTEX_DATA_DIR 必须在 import app 前设置（core.config 模块级 settings 读取），
因此放在 conftest 顶层（pytest 保证 conftest 先于测试模块加载）。
"""

from __future__ import annotations

import asyncio
import os
import tempfile

_os_environ_test_dir = tempfile.mkdtemp(prefix="cortex-test-")
os.environ.setdefault("CORTEX_DATA_DIR", _os_environ_test_dir)

import pytest
from httpx import ASGITransport, AsyncClient


@pytest.fixture
async def client():
    """ASGI 测试客户端：手动触发 lifespan + 每个测试独立空库。

    drop_all + create_all 在 lifespan 之后执行，保证每个测试从空库开始
    （lifespan 内部 create_all 先建表，再清空重建以隔离数据）。
    """
    from main import app
    from core.database import Base, engine

    async with app.router.lifespan_context(app):
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.drop_all)
            await conn.run_sync(Base.metadata.create_all)
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
            yield c


@pytest.fixture
def app_data_dir() -> str:
    """当前测试数据目录（来自环境变量）。"""
    from core.config import settings

    return str(settings.data_dir)


@pytest.fixture(autouse=True)
async def _reset_checkpointer():
    """每测试后关闭 checkpoint 单例（AsyncSqliteSaver 持 aiosqlite 连接绑定事件循环）。

    pytest-asyncio `function` 级循环：单例连接跨测试复用会报 "attached to a different loop"。
    同时取消仍在运行的后台 Agent 任务（onboarding 会后台起 plan_generate），避免 event loop
    关闭时 aiosqlite 连接线程尝试上报异常（"Event loop is closed"）。
    """
    yield
    from services.agent.runner import ACTIVE_RUNS, cancel_run

    for run_id in list(ACTIVE_RUNS):
        task = ACTIVE_RUNS.get(run_id)
        if task is not None and not task.done():
            cancel_run(run_id)
            try:
                await task
            except (asyncio.CancelledError, Exception):  # noqa: BLE001
                pass
    from services.agent.checkpointer import close_checkpointer

    await close_checkpointer()
