"""FSRS 遗忘曲线卡片 + 复习队列（M6）。"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from core.database import Base
from core.workspace import WorkspaceScopedMixin


class FsrsCard(WorkspaceScopedMixin, Base):
    __tablename__ = "fsrs_cards"

    id: Mapped[int] = mapped_column(primary_key=True)
    topic: Mapped[str] = mapped_column(String(128), index=True)
    question: Mapped[str] = mapped_column(Text)
    answer: Mapped[str] = mapped_column(Text, default="")
    ease: Mapped[float] = mapped_column(Float, default=2.5)  # FSRS ease
    stability: Mapped[float] = mapped_column(Float, default=0.0)
    difficulty: Mapped[float] = mapped_column(Float, default=0.0)
    due_date: Mapped[datetime] = mapped_column(DateTime, index=True)
    state: Mapped[int] = mapped_column(Integer, default=0)  # FSRS State: New=0/Learning=1/Review=2/Relearning=3
    last_review: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    # 防回音调度（升级自 Feynman-Loop scheduling.py）：费曼讲回去后的上次原文 + 理解度。
    # 用字符相似度检测"近逐字复读"，复读/过早复讲不延长间隔。
    last_explanation: Mapped[str | None] = mapped_column(Text, nullable=True)
    understanding_level: Mapped[float | None] = mapped_column(Float, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


class RevisionQueue(WorkspaceScopedMixin, Base):
    __tablename__ = "revision_queue"

    id: Mapped[int] = mapped_column(primary_key=True)
    card_id: Mapped[int] = mapped_column(ForeignKey("fsrs_cards.id"), index=True)
    due_at: Mapped[datetime] = mapped_column(DateTime, index=True)
    done: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
