"""资料 schema。"""

from __future__ import annotations

from pydantic import BaseModel, Field


class MaterialGenerate(BaseModel):
    topic: str = Field(min_length=1, max_length=128)


class MaterialImport(BaseModel):
    title: str = Field(min_length=1, max_length=256)
    content: str = Field(min_length=10, max_length=20000)
    topic: str | None = None


class MaterialFeedback(BaseModel):
    correct: bool


class MaterialFavorite(BaseModel):
    """收藏切换请求体（POST /materials/{id}/favorite）。"""

    favorite: bool
