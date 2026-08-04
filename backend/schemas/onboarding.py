"""onboarding 引导 schema。"""

from __future__ import annotations

from datetime import date

from pydantic import BaseModel, Field


class OnboardingComplete(BaseModel):
    goal: str = Field(min_length=1, max_length=1000)
    title: str | None = None  # 目标标题（默认取 goal 截断）
    nickname: str | None = None
    background: str | None = None
    deadline: date | None = None
    provider_id: int | None = None  # 已有 provider 时激活它
