"""Cortex 全局配置。

本地单用户应用，无认证：所有配置均可由环境变量（CORTEX_ 前缀）覆盖，
默认值即可直接运行。数据默认落在 %APPDATA%/CareerCoach/，测试可用
CORTEX_DATA_DIR 指到临时目录隔离。
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


def _default_data_dir() -> Path:
    """默认本地数据目录：%APPDATA%/CareerCoach（Win），否则 ~/.config/CareerCoach。"""
    base = os.environ.get("APPDATA") or str(Path.home() / ".config")
    return Path(base) / "CareerCoach"


class Settings(BaseSettings):
    app_name: str = "Cortex"
    app_env: Literal["desktop", "web_private", "test"] = "desktop"
    host: str = "127.0.0.1"
    port: int = 8087
    log_level: str = "INFO"

    # 本地数据根目录（由 CORTEX_DATA_DIR 环境变量覆盖，测试隔离用）
    data_dir: Path = _default_data_dir()
    database_url_override: str | None = None
    max_upload_bytes: int = 10 * 1024 * 1024

    # 前端 CORS 来源（逗号分隔；本地 Web 开发端口为 5175）
    cors_origins: str = "http://localhost:5175,http://127.0.0.1:5175,http://localhost:8080,http://127.0.0.1:8080"

    # ── BYOK 默认兜底 provider（M1 起可存入 providers 表，此处仅保证无配置也能启动） ──
    llm_base_url: str = "https://api.deepseek.com/v1"
    llm_model: str = "deepseek-v4-flash"
    llm_api_key: str = ""
    llm_timeout_seconds: float = 60.0

    auth_secret: str = "change-me-in-production"
    access_token_minutes: int = 15
    refresh_token_days: int = 30

    # ── token 预算预警 ──
    token_budget: int = 50000  # 用量达 80% 即预警

    model_config = SettingsConfigDict(
        env_prefix="CORTEX_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @property
    def database_url(self) -> str:
        """SQLite 数据库 URL，文件位于 {data_dir}/data/app.db。"""
        if self.database_url_override:
            return self.database_url_override
        db_path = self.data_dir / "data" / "app.db"
        return f"sqlite+aiosqlite:///{db_path.as_posix()}"

    @property
    def checkpoint_db_path(self) -> str:
        """LangGraph checkpoint 独立 SQLite（不与 app.db 共用，避免与 Base.metadata/drop_all 交互）。

        AsyncSqliteSaver 自管表，测试 drop_all 不影响该文件；测试靠 CORTEX_DATA_DIR 隔离。
        """
        db_path = self.data_dir / "data" / "checkpoints.db"
        return f"sqlite+aiosqlite:///{db_path.as_posix()}"

    def ensure_dirs(self) -> None:
        """按计划的数据目录规范创建本地数据分类目录。"""
        if self.app_env == "web_private" and not os.environ.get("CORTEX_DATA_DIR"):
            raise RuntimeError("CORTEX_DATA_DIR is required when CORTEX_APP_ENV=web_private")
        if self.app_env == "web_private" and self.auth_secret == "change-me-in-production":
            raise RuntimeError("CORTEX_AUTH_SECRET must be changed when CORTEX_APP_ENV=web_private")

        subs = (
            "config",
            "data",
            "knowledge/materials",
            "knowledge/imported",
            "knowledge/index",
            "uploads",
            "vault",
            "exports",
            "logs",
            "cache",
        )
        for sub in subs:
            (self.data_dir / sub).mkdir(parents=True, exist_ok=True)


settings = Settings()
