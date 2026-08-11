"""学习任务 schema。"""

from __future__ import annotations

from pydantic import BaseModel
from datetime import date


class TaskUpdate(BaseModel):
    status: str  # todo/doing/done/skipped
    scheduled_date: date | None = None


class TaskActionRequest(BaseModel):
    action: str
    scheduled_date: date | None = None
    reason: str = ""
