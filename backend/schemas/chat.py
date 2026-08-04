"""对话请求/响应 schema。"""

from __future__ import annotations

from pydantic import BaseModel, Field


class ConversationCreate(BaseModel):
    title: str | None = Field(default=None, max_length=128)


class ChatRequest(BaseModel):
    content: str = Field(min_length=1, max_length=8000)
