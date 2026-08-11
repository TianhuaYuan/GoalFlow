"""知识库资料：AI 生成（可溯源）+ 用户导入（知识库双通道）。"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import Boolean, DateTime, Integer, String, Text, event, func
from sqlalchemy.orm import Mapped, mapped_column

from core.database import Base, engine
from core.workspace import WorkspaceScopedMixin


class Material(WorkspaceScopedMixin, Base):
    __tablename__ = "materials"

    id: Mapped[int] = mapped_column(primary_key=True)
    content_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True)  # 幂等去重
    title: Mapped[str] = mapped_column(String(256))
    content: Mapped[str] = mapped_column(Text, default="")
    source: Mapped[str] = mapped_column(String(16), default="generated")  # generated/imported
    source_url: Mapped[str] = mapped_column(String(512), default="")  # 溯源引用
    topic: Mapped[str] = mapped_column(String(128), default="")  # 归属知识点
    favorite: Mapped[bool] = mapped_column(Boolean, default=False)  # 搜索收藏（星标）
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "title": self.title,
            "source": self.source,
            "source_url": self.source_url,
            "topic": self.topic,
            "favorite": bool(self.favorite),
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }


# 幂等迁移：create_all 不修改已存在的表，老库需手动补 favorite 列。
# 与 main.py lifespan 里 skill_topics/usage_records/targets 补列同一 PRAGMA 查缺模式
# （无迁移框架），此处用 sync_engine "connect" 事件在连接建立时执行，
# 重复启动安全；全新库（表未建）时 create_all 会带 favorite 建表，try/except 跳过即可。
@event.listens_for(engine.sync_engine, "connect")
def _ensure_favorite_column(dbapi_conn, _record):
    """老库 materials 表缺 favorite 列时补列：PRAGMA 查缺 + try/except 幂等。"""
    cursor = dbapi_conn.cursor()
    try:
        columns = {row[1] for row in cursor.execute("PRAGMA table_info(materials)").fetchall()}
        if "favorite" not in columns:
            cursor.execute("ALTER TABLE materials ADD COLUMN favorite BOOLEAN DEFAULT 0")
    except Exception:  # noqa: BLE001 —— 表未建（全新库）/不可变，create_all 会带 favorite 建表，跳过
        pass
    finally:
        cursor.close()
