"""目标 schema。"""

from __future__ import annotations

from datetime import date

from pydantic import BaseModel, Field


class TargetCreate(BaseModel):
    title: str = Field(min_length=1, max_length=128)
    description: str = ""
    deadline: date | None = None
    is_active: bool = True


class TargetUpdate(BaseModel):
    title: str | None = None
    description: str | None = None
    status: str | None = None  # active/paused/archived
    deadline: date | None = None
    is_active: bool | None = None


class TargetParse(BaseModel):
    text: str = Field(min_length=1, max_length=1000)
