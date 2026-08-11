"""token 用量记录（按功能标签，支撑 token 透明/用量面板）。

request_id 幂等去重：同一请求（request_id）不重复记账，重试/重放安全。
唯一约束名固定 uq_usage_records_request_id，便于 lifespan 幂等迁移对齐。
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, Integer, String, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from core.database import Base
from core.workspace import WorkspaceScopedMixin


class UsageRecord(WorkspaceScopedMixin, Base):
    __tablename__ = "usage_records"
    __table_args__ = (UniqueConstraint("request_id", name="uq_usage_records_request_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    feature: Mapped[str] = mapped_column(String(32), index=True)  # 对话/判卷/MRI/MetaCoach...
    provider: Mapped[str] = mapped_column(String(32), default="")
    model: Mapped[str] = mapped_column(String(128), default="")
    prompt_tokens: Mapped[int] = mapped_column(Integer, default=0)
    completion_tokens: Mapped[int] = mapped_column(Integer, default=0)
    request_id: Mapped[str | None] = mapped_column(String(64), index=True, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), index=True)

    @property
    def total_tokens(self) -> int:
        return self.prompt_tokens + self.completion_tokens
