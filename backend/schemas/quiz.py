"""自测题 schema。"""

from __future__ import annotations

from pydantic import BaseModel, Field


class QuizGenerate(BaseModel):
    topic: str = Field(min_length=1, max_length=128)
    count: int = Field(default=3, ge=1, le=10)


class QuizAttemptSubmit(BaseModel):
    question_id: int
    user_answer: str = Field(min_length=1, max_length=4000)
