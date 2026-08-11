"""单用户画像（本地应用：无用户表，profile 单行）。"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import Boolean, DateTime, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from core.database import Base
from core.workspace import WorkspaceScopedMixin


class Profile(WorkspaceScopedMixin, Base):
    __tablename__ = "profile"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    nickname: Mapped[str] = mapped_column(String(64), default="")
    background: Mapped[str] = mapped_column(Text, default="")  # 学习背景（学历/专业/起点）
    goal: Mapped[str] = mapped_column(Text, default="")  # 总体目标
    style_preference: Mapped[str] = mapped_column(Text, default="")  # 学习风格偏好
    onboarding_done: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), onupdate=func.now()
    )

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "nickname": self.nickname,
            "background": self.background,
            "goal": self.goal,
            "style_preference": self.style_preference,
            "onboarding_done": self.onboarding_done,
        }
