# Cortex 部署

> 更新于 2026-08-13。双部署模式：`desktop`（默认）/ `web_private`。

---

## 1. desktop（本地单机，默认）

- `CORTEX_APP_ENV=desktop`（默认），数据落在 `%APPDATA%/CareerCoach/`（可用 `CORTEX_DATA_DIR` 覆盖）。
- SQLite + WAL + 外键；LangGraph checkpoint 独立 `checkpoints.db`。
- 无认证：lifespan 自动创建 local owner（`ensure_local_owner`）+ 默认 Workspace。
- 仅监听 loopback（host 默认 127.0.0.1，port 8087）。**不可直接暴露公网**。
- 前端 `npm run dev` :5175 → `/api` 代理到 8087；生产由 FastAPI 直接托管 `frontend/dist` 静态资源。

## 2. web_private（私有 Web 部署）

```bash
CORTEX_APP_ENV=web_private \
CORTEX_DATA_DIR=/data/cortex \
CORTEX_AUTH_SECRET=<真实随机 secret> \
CORTEX_DATABASE_URL_OVERRIDE=postgresql+asyncpg://cortex:pass@db/cortex \
uvicorn main:app --port 8087
```

Docker 方式：

```bash
docker compose -f docker-compose.yml -f docker-compose.postgres.yml up --build
```

**强制前置（启动即抛错）**：
- `CORTEX_DATA_DIR` 必填
- `CORTEX_AUTH_SECRET` 必填且不能是默认值

**安全边界**：
- 认证：Email/Password + Argon2id + HS256 JWT（access 15min / refresh 30d，refresh 只存 hash，轮换）。
- 白名单路径（`/api/health`、`/api/auth/*`、`/docs` 等）外一律 401；workspace_id 从 token 解析，注入所有 ORM 读写。
- CSP `default-src 'self'`（web_private 才追加）；Provider URL **SSRF 防护**（拒绝 private/loopback/link-local/reserved/metadata）。
- 首个用户经 `POST /api/auth/bootstrap` 创建 owner，之后关闭开放注册。

## 3. 目录结构（`{data_dir}/`）

```
config/            providers 等配置
data/              app.db（业务数据）+ checkpoints.db（LangGraph checkpoint）
knowledge/materials|imported|index  资料与 ChromaDB 向量索引
uploads/           附件
vault/             Obsidian 导出库（含 .git 基线，git diff 审批用）
exports/           zip/CSV/PDF 导出
logs/ cache/
```

## 4. 打包

- 后端支持 PyInstaller（dev 依赖 `pyinstaller>=6.21`），打包后随附 `static/` 前端资源由 FastAPI 挂载。
- 构建产物注意 Vite `build.emptyOutDir:false`（避免运行环境 safe-delete 拦截）。
