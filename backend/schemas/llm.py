"""LLM provider 请求/响应 schema。"""

from __future__ import annotations

from pydantic import BaseModel, Field


class ProviderCreate(BaseModel):
    name: str = Field(min_length=1, max_length=64)
    provider_type: str  # deepseek/openai/qwen/ollama，或自定义（需给 base_url）
    base_url: str | None = None
    api_key: str = ""
    model: str = Field(min_length=1, max_length=128)
    is_active: bool = False


class ProviderUpdate(BaseModel):
    name: str | None = None
    base_url: str | None = None
    api_key: str | None = None
    model: str | None = None
    is_active: bool | None = None


class TestResult(BaseModel):
    ok: bool
    message: str
    usage: dict | None = None
