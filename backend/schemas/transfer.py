"""迁移探针 schema。"""

from __future__ import annotations

from pydantic import BaseModel, Field


class TransferAnswer(BaseModel):
    question: str = Field(min_length=1)
    user_answer: str = Field(min_length=1, max_length=4000)
