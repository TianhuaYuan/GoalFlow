from __future__ import annotations

from pydantic import BaseModel, Field


class CreateAssessmentRequest(BaseModel):
    subject: str = Field(min_length=1, max_length=128)
    mode: str = Field(default="quiz", max_length=32)


class SubmitAssessmentAnswer(BaseModel):
    presentation_id: int
    user_answer: str = Field(min_length=1, max_length=20000)


class CreateInterviewRequest(BaseModel):
    subject: str = Field(min_length=1, max_length=128)
    target_id: int | None = None
    resume_material_id: int | None = None
    jd_material_id: int | None = None
    difficulty: int = Field(default=2, ge=1, le=5)


class SubmitInterviewTurn(BaseModel):
    turn_id: int
    answer: str = Field(min_length=1, max_length=30000)
