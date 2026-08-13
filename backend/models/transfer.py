"""迁移探针（计划飞轮第④步：同一盲区换新场景再考，量化改善）。

Transfer = 能否把盲区教训应用到没见过的场景，而非复述。
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, Float, ForeignKey, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from core.database import Base
from core.workspace import WorkspaceScopedMixin


class TransferAttempt(WorkspaceScopedMixin, Base):
    __tablename__ = "transfer_attempts"

    id: Mapped[int] = mapped_column(primary_key=True)
    blindspot_id: Mapped[int] = mapped_column(ForeignKey("blindspot_profiles.id"), index=True)
    question: Mapped[str] = mapped_column(Text)
    user_answer: Mapped[str] = mapped_column(Text, default="")
    score: Mapped[float] = mapped_column(Float, default=0.0)  # 0-1，迁移得分
    evaluated_by: Mapped[str] = mapped_column(String(16), default="llm")
    feedback: Mapped[str] = mapped_column(Text, default="")
    evidence_failures: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
