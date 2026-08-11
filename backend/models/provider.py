"""LLM Provider 配置模型（BYOK 本地存储）。

本地单用户：api_key 直接存本地 SQLite（桌面打包阶段再迁移到 OS keyring）。
provider_type 决定预设 base_url（OpenAI 兼容端点统一由 AsyncOpenAI 客户端覆盖）。
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import Boolean, DateTime, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from core.database import Base
from core.workspace import WorkspaceScopedMixin

# provider_type 预设（Cherry Studio/NextChat 同款思路：预设地址，用户只填 key/模型）
PROVIDER_PRESETS: dict[str, dict] = {
    "deepseek": {"base_url": "https://api.deepseek.com/v1", "needs_key": True, "label": "DeepSeek"},
    "openai": {"base_url": "https://api.openai.com/v1", "needs_key": True, "label": "OpenAI"},
    "qwen": {"base_url": "https://dashscope.aliyuncs.com/compatible-mode/v1", "needs_key": True, "label": "通义千问"},
    "ollama": {"base_url": "http://localhost:11434/v1", "needs_key": False, "label": "Ollama 本地"},
}


class LLMProvider(WorkspaceScopedMixin, Base):
    __tablename__ = "providers"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(64))
    provider_type: Mapped[str] = mapped_column(String(32), index=True)
    base_url: Mapped[str] = mapped_column(String(256))
    api_key: Mapped[str] = mapped_column(Text, default="")
    model: Mapped[str] = mapped_column(String(128))
    is_active: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), onupdate=func.now()
    )

    @property
    def masked_key(self) -> str:
        """API key 打码（cherry-studio 设计：接口只回 masked，明文只在服务端）。"""
        k = self.api_key or ""
        if not k:
            return ""
        return f"{k[:4]}…{k[-4:]}" if len(k) > 8 else "••••"

    def to_dict(self, *, include_key: bool = False) -> dict:
        d = {
            "id": self.id,
            "name": self.name,
            "provider_type": self.provider_type,
            "base_url": self.base_url,
            "model": self.model,
            "is_active": self.is_active,
            "masked_api_key": self.masked_key,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }
        if include_key:
            d["api_key"] = self.api_key  # 仅服务端内部使用
        return d
