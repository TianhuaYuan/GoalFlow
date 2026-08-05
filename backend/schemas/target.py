"""目标 schema。"""

from __future__ import annotations

from datetime import date

from pydantic import BaseModel, Field


class TargetCreate(BaseModel):
    title: str = Field(min_length=1, max_length=128)
    description: str = ""
    deadline: date | None = None
    acceptance_criteria: str | None = None  # 验收标准（自然语言，可量化）
    is_active: bool = True


class TargetUpdate(BaseModel):
    title: str | None = None
    description: str | None = None
    status: str | None = None  # active/paused/archived
    deadline: date | None = None
    acceptance_criteria: str | None = None
    is_active: bool | None = None


class TargetParse(BaseModel):
    text: str = Field(min_length=1, max_length=1000)


class CalibrationApply(BaseModel):
    """应用一条校准建议：field 限定 deadline / acceptance_criteria / title。"""

    field: str  # deadline / acceptance_criteria / title
    value: str | None = None
