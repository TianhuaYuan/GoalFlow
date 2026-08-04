"""费曼讲回去 schema。"""

from __future__ import annotations

from pydantic import BaseModel, Field


class FeynmanEvaluate(BaseModel):
    topic: str = Field(min_length=1, max_length=128)
    explanation: str = Field(min_length=5, max_length=4000)
