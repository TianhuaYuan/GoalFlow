"""对话请求/响应 schema。"""

from __future__ import annotations

from pydantic import BaseModel, Field


class ConversationCreate(BaseModel):
    title: str | None = Field(default=None, max_length=128)


class ConversationUpdate(BaseModel):
    title: str = Field(min_length=1, max_length=128)


class ChatRequest(BaseModel):
    content: str = Field(min_length=1, max_length=8000)
    # 可选模型引用：支持 "model@providerId" 复合 key（NextChat 约定，按最后一个 @ 切分）。
    # 缺省时回退到当前激活的单一 provider。
    model: str | None = Field(default=None, max_length=128)
    attachment_ids: list[int] = Field(default_factory=list, max_length=5)
