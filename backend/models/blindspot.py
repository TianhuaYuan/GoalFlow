"""认知模式盲区画像（MRI 核心输出，M5 实现聚类）。"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, Integer, JSON, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from core.database import Base
from core.workspace import WorkspaceScopedMixin


class BlindspotProfile(WorkspaceScopedMixin, Base):
    __tablename__ = "blindspot_profiles"

    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(String(128))  # 如"总是忽略边界条件"
    pattern_type: Mapped[str] = mapped_column(String(32), index=True)  # 费曼 7 类缺口
    description: Mapped[str] = mapped_column(Text, default="")
    evidence: Mapped[list] = mapped_column(JSON, default=list)  # 支撑证据（答题记录快照）
    severity: Mapped[int] = mapped_column(Integer, default=2)  # 1-3
    status: Mapped[str] = mapped_column(String(16), default="open")  # open/confirmed/resolved
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), onupdate=func.now()
    )
