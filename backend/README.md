# Cortex Backend

本地 AI 学习规划工具后端（FastAPI + SQLAlchemy async + SQLite）。

## 开发

```bash
uv sync          # 安装依赖（.venv）
uv run pytest    # 跑测试
uv run uvicorn main:app --reload
```

数据默认落在 `%APPDATA%/CareerCoach/`，测试时自动用临时目录隔离。
