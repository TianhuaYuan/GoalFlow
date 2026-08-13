"""Interview schema（从 schemas/assessment.py 拆出：assessment 已下线，interview 独立）。"""

from __future__ import annotations

from pydantic import BaseModel, Field


class CreateInterviewRequest(BaseModel):
    subject: str = Field(min_length=1, max_length=128)
    target_id: int | None = None
    resume_material_id: int | None = None
    jd_material_id: int | None = None
    difficulty: int = Field(default=2, ge=1, le=5)


class SubmitInterviewTurn(BaseModel):
    turn_id: int
    answer: str = Field(min_length=1, max_length=30000)
