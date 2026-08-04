"""随手记 schema。"""

from __future__ import annotations

from pydantic import BaseModel, Field


class NoteCreate(BaseModel):
    content: str = Field(min_length=1, max_length=4000)
    title: str | None = None
