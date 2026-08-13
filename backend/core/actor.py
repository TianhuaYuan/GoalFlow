from __future__ import annotations

from contextvars import ContextVar

# 本地单用户：workspace 恒为 1（保留 ContextVar 供 runner/测试隔离，未来多工作区可扩展）。
current_workspace_id: ContextVar[int] = ContextVar("current_workspace_id", default=1)


def set_workspace(workspace_id: int):
    return current_workspace_id.set(workspace_id)
