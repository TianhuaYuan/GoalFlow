"""Meta-Coach 教学策略（进化闭环：新版本替换旧版本，可回滚）。"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, Integer, JSON, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from core.database import Base
from core.workspace import WorkspaceScopedMixin


class CoachPolicy(WorkspaceScopedMixin, Base):
    __tablename__ = "coach_policies"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(64), index=True)
    content: Mapped[dict] = mapped_column(JSON, default=dict)  # 策略参数
    version: Mapped[int] = mapped_column(Integer, default=1)
    status: Mapped[str] = mapped_column(String(16), default="active")  # active/draft/archived
    rationale: Mapped[str] = mapped_column(Text, default="")  # 进化原因（复测差值）
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
