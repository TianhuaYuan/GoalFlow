"""知识库资料：AI 生成（可溯源）+ 用户导入（知识库双通道）。"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from core.database import Base


class Material(Base):
    __tablename__ = "materials"

    id: Mapped[int] = mapped_column(primary_key=True)
    content_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True)  # 幂等去重
    title: Mapped[str] = mapped_column(String(256))
    content: Mapped[str] = mapped_column(Text, default="")
    source: Mapped[str] = mapped_column(String(16), default="generated")  # generated/imported
    source_url: Mapped[str] = mapped_column(String(512), default="")  # 溯源引用
    topic: Mapped[str] = mapped_column(String(128), default="")  # 归属知识点
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "title": self.title,
            "source": self.source,
            "source_url": self.source_url,
            "topic": self.topic,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }
