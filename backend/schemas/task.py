"""学习任务 schema。"""

from __future__ import annotations

from pydantic import BaseModel


class TaskUpdate(BaseModel):
    status: str  # todo/doing/done/skipped
