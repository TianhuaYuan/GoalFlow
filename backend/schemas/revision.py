"""复习 schema。"""

from __future__ import annotations

from pydantic import BaseModel, Field


class RevisionReview(BaseModel):
    rating: int = Field(ge=1, le=4, description="1=Again 2=Hard 3=Good 4=Easy")
