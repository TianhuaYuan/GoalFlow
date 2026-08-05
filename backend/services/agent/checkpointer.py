"""LangGraph checkpoint 持久化（自建，唯一自研块）。

cr-agent 无 checkpoint / human-in-the-loop，本模块自建：
- 独立 checkpoints.db（AsyncSqliteSaver 自管表），与 app.db 的 Base.metadata /
  conftest drop_all 零交互，测试隔离靠 CORTEX_DATA_DIR 临时目录
- 长生命周期单例：持久 aiosqlite 连接 + setup() 建表（`from_conn_string` 是
  asynccontextmanager，连接随 `async with` 关闭，不适合跨 run 复用）
"""
import aiosqlite
from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver

from core.config import settings

_checkpointer: AsyncSqliteSaver | None = None
_conn: aiosqlite.Connection | None = None


async def make_checkpointer() -> AsyncSqliteSaver:
    """返回进程级单例 AsyncSqliteSaver（持久连接，跨 run / resume 复用）。"""
    global _checkpointer, _conn
    if _checkpointer is None:
        db_path = settings.data_dir / "data" / "checkpoints.db"
        db_path.parent.mkdir(parents=True, exist_ok=True)
        _conn = await aiosqlite.connect(db_path)
        _checkpointer = AsyncSqliteSaver(_conn)
        await _checkpointer.setup()
    return _checkpointer


async def close_checkpointer() -> None:
    """关闭 checkpoint 连接（应用退出 / 测试清理用）。"""
    global _checkpointer, _conn
    if _conn is not None:
        try:
            await _conn.close()
        except Exception:  # noqa: BLE001
            pass
    _checkpointer = None
    _conn = None
