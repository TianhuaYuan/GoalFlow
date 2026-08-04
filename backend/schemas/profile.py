"""用户画像 schema。"""

from __future__ import annotations

from pydantic import BaseModel


class ProfileUpdate(BaseModel):
    nickname: str | None = None
    background: str | None = None
    goal: str | None = None
    style_preference: str | None = None
