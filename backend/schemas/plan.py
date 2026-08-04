"""学习计划 schema。"""

from __future__ import annotations

from pydantic import BaseModel, Field


class PlanGenerate(BaseModel):
    target_id: int
    duration_days: int | None = Field(default=None, ge=7, le=180)  # 可选：总时长覆盖


class PlanStageItem(BaseModel):
    title: str
    description: str = ""
    duration_days: int = 7
    tasks: list[dict] = []  # [{title, description, task_type}]


class PlanSpec(BaseModel):
    """LLM 生成的路线结构（parse 后用于落库）。"""

    plan_title: str
    description: str = ""
    stages: list[PlanStageItem]
