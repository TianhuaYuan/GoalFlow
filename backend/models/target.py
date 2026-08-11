"""目标管理：目标 → 学习计划 → 阶段 → 任务（M3 路线闭环的核心表）。"""

from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import Date, DateTime, ForeignKey, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from core.database import Base
from core.workspace import WorkspaceScopedMixin


class LearningTarget(WorkspaceScopedMixin, Base):
    __tablename__ = "targets"

    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(String(128))
    description: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(16), default="active")  # active/paused/archived
    is_active: Mapped[bool] = mapped_column(default=False)  # 多目标切换：当前激活目标
    deadline: Mapped[date | None] = mapped_column(Date, nullable=True)
    # 验收标准（目标管理补全）：达到什么程度算完成（可量化，自然语言）。
    # 目标校准（/api/targets/{id}/calibrate）按进度建议加严/精简该项。
    acceptance_criteria: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), onupdate=func.now()
    )

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "title": self.title,
            "description": self.description,
            "status": self.status,
            "is_active": self.is_active,
            "deadline": self.deadline.isoformat() if self.deadline else None,
            "acceptance_criteria": self.acceptance_criteria,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }


class LearningPlan(WorkspaceScopedMixin, Base):
    __tablename__ = "learning_plans"

    id: Mapped[int] = mapped_column(primary_key=True)
    target_id: Mapped[int] = mapped_column(ForeignKey("targets.id"), index=True)
    title: Mapped[str] = mapped_column(String(128))
    description: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(16), default="draft")  # draft/active/completed
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), onupdate=func.now()
    )


class PlanStage(WorkspaceScopedMixin, Base):
    __tablename__ = "plan_stages"

    id: Mapped[int] = mapped_column(primary_key=True)
    plan_id: Mapped[int] = mapped_column(ForeignKey("learning_plans.id"), index=True)
    title: Mapped[str] = mapped_column(String(128))
    description: Mapped[str] = mapped_column(Text, default="")
    order_index: Mapped[int] = mapped_column(Integer, default=0)
    duration_days: Mapped[int] = mapped_column(Integer, default=7)
    status: Mapped[str] = mapped_column(String(16), default="todo")  # todo/doing/done
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


class LearningTask(WorkspaceScopedMixin, Base):
    __tablename__ = "learning_tasks"

    id: Mapped[int] = mapped_column(primary_key=True)
    plan_id: Mapped[int | None] = mapped_column(ForeignKey("learning_plans.id"), nullable=True)
    stage_id: Mapped[int | None] = mapped_column(ForeignKey("plan_stages.id"), nullable=True)
    title: Mapped[str] = mapped_column(String(128))
    description: Mapped[str] = mapped_column(Text, default="")
    task_type: Mapped[str] = mapped_column(String(16), default="learn")  # learn/quiz/review/feynman
    scheduled_date: Mapped[date | None] = mapped_column(Date, nullable=True, index=True)
    status: Mapped[str] = mapped_column(String(16), default="todo")  # todo/doing/done/skipped
    depends_on: Mapped[str | None] = mapped_column(String(256), nullable=True)  # 逗号分隔 task id
    importance: Mapped[int] = mapped_column(Integer, default=0)  # M4 自适应加密
    source_proposal_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    idempotency_key: Mapped[str | None] = mapped_column(String(160), unique=True, nullable=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    completed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "plan_id": self.plan_id,
            "stage_id": self.stage_id,
            "title": self.title,
            "description": self.description,
            "task_type": self.task_type,
            "scheduled_date": self.scheduled_date.isoformat() if self.scheduled_date else None,
            "status": self.status,
            "depends_on": self.depends_on,
            "importance": self.importance,
        }
