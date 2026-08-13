"""技能能力：主题/图谱边/掌握度（能力图谱与自适应回灌的基础）。"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, Float, ForeignKey, Integer, JSON, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from core.database import Base
from core.workspace import WorkspaceScopedMixin


class SkillTopic(WorkspaceScopedMixin, Base):
    __tablename__ = "skill_topics"

    id: Mapped[int] = mapped_column(primary_key=True)
    plan_id: Mapped[int | None] = mapped_column(ForeignKey("learning_plans.id"), nullable=True)
    name: Mapped[str] = mapped_column(String(128), unique=True, index=True)
    description: Mapped[str] = mapped_column(Text, default="")
    current_mastery: Mapped[float] = mapped_column(Float, default=0.0)  # 0-1
    adjust_reason: Mapped[str] = mapped_column(Text, default="")  # M4 回灌时记录原因
    status: Mapped[str] = mapped_column(String(16), default="learning")  # planned/learning/weak/mastered
    # BKT（贝叶斯知识追踪）参数，None 表示用默认值（见 services/bkt.py）。
    # 首次自适应回灌后写入，后续读回做技能级参数持久化。
    p_learn: Mapped[float | None] = mapped_column(Float, nullable=True)
    p_forget: Mapped[float | None] = mapped_column(Float, nullable=True)
    p_slip: Mapped[float | None] = mapped_column(Float, nullable=True)
    p_guess: Mapped[float | None] = mapped_column(Float, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "name": self.name,
            "description": self.description,
            "current_mastery": self.current_mastery,
            "adjust_reason": self.adjust_reason,
            "status": self.status,
        }


class SkillGraphEdge(WorkspaceScopedMixin, Base):
    """能力图谱边：source → target（relation=prerequisite/related 等）。"""

    __tablename__ = "skill_graph_edges"

    id: Mapped[int] = mapped_column(primary_key=True)
    source: Mapped[str] = mapped_column(String(128), index=True)
    target: Mapped[str] = mapped_column(String(128), index=True)
    relation: Mapped[str] = mapped_column(String(32), default="prerequisite")


class MasteryScore(WorkspaceScopedMixin, Base):
    """掌握度快照：维度分 + 判定（判卷/费曼评估后写入）。"""

    __tablename__ = "mastery_scores"

    id: Mapped[int] = mapped_column(primary_key=True)
    topic: Mapped[str] = mapped_column(String(128), index=True)
    score: Mapped[float] = mapped_column(Float, default=0.0)  # 0-1 综合
    dim_scores: Mapped[dict] = mapped_column(JSON, default=dict)  # 维度明细
    verdict: Mapped[str] = mapped_column(String(32), default="learning")  # learning/weak/mastered
    source: Mapped[str] = mapped_column(String(32), default="quiz")  # quiz/feynman/review
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
