> **状态：已归档（2026-08-13）**。本文为历史决策/过程文档，保留供演进上下文参考；当前实现以 `docs/ARCHITECTURE.md` 与最新源码为准。

# Cortex Web Learning Loop Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use `executing-plans` to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 将 Cortex 从本地桌面式单用户学习工具升级为可私有部署的 Web 应用，并以事件驱动的学习闭环架构替代现有的 Supervisor-Worker 主叙事。

**Architecture:** Web V1 采用 Nginx 反向代理 React 静态站点与 FastAPI，后端和数据卷不直接暴露公网。产品内核采用 `LearningEvent → EvidenceLedger → LearningState → StudyPolicy → Intervention` 的受控闭环；LLM Agent 仅作为产生证据、内容和建议的能力模块，不能直接修改学习状态。

**Tech Stack:** React 19、TypeScript、Vite 6、FastAPI、SQLAlchemy async、SQLite WAL、LangGraph、Docker Compose、Nginx、pytest。

---

## 0. 范围与不可变约束

### V1 已批准范围

- 私有单用户 Web 部署；仅允许部署在内网、Tailscale、Cloudflare Access 或已有身份网关之后。
- 前端移动端适配、固定双侧栏、Chat 会话生命周期、Chat 附件、演示数据。
- 以事件驱动学习闭环替换 Agent 主调度边界；保留现有 Agent 功能作为受限能力。

### V1 明确不做

- 不发布无认证的公网产品。
- 不做多租户、注册、支付、团队空间、协作编辑。
- 不让 Agent 之间以无约束群聊方式循环协商。
- 不自动执行 Git commit、push、rebase 或删除真实用户数据。

### V1 完成定义

- `docker compose up --build` 后，仅通过一个 Web 端口访问 Cortex。
- 数据库、上传文件、向量索引在容器重启后保留。
- 375px、768px、1024px、1440px 下无横向页面溢出；桌面双侧栏保持固定，中间内容独立滚动。
- Chat 可创建、自动命名、重命名、删除、上传并绑定附件；附件内容会进入当前轮上下文。
- 演示数据可重复插入而不重复；可显式清除演示数据。
- 新增学习事件、证据、状态和干预提案具有可追溯关联。

## 1. 文件地图

| 文件 | 责任 |
|---|---|
| `backend/core/config.py` | Web/桌面运行模式、数据目录、CORS、上传上限配置 |
| `backend/core/migrations.py` | SQLite schema v2、v3 增量迁移 |
| `backend/models/conversation.py` | Conversation、Message、ConversationAttachment ORM |
| `backend/models/learning_event.py` | LearningEvent、EvidenceRecord、InterventionProposal ORM |
| `backend/schemas/chat.py` | 会话重命名、附件和聊天请求 DTO |
| `backend/schemas/learning.py` | 事件、证据、提案 DTO |
| `backend/routers/conversations.py` | 会话 CRUD、自动标题、附件绑定、上下文组装 |
| `backend/routers/learning.py` | 事件、证据、干预提案查询和确认接口 |
| `backend/services/conversation_attachments.py` | 复用材料文件解析，维护会话附件 |
| `backend/services/learning/event_bus.py` | 事件发布和同步订阅分派 |
| `backend/services/learning/policy.py` | 确定性干预决策；唯一能将提案变为执行动作的模块 |
| `backend/services/learning/state.py` | 由证据更新掌握度、盲区与复习信号 |
| `backend/scripts/seed_demo.py` | 幂等插入、清理演示数据 |
| `frontend/src/components/layout/AppShell.tsx` | 侧栏/工作台的可访问抽屉状态 |
| `frontend/src/App.css` | 固定三栏、响应式断点、移动端 Chat 与页面网格 |
| `frontend/src/components/ChatBox.tsx` | 会话菜单、上传、附件展示、标题编辑与错误反馈 |
| `frontend/src/api.ts` | 支持 multipart 请求及一致错误处理 |
| `frontend/src/types.ts` | Conversation、Attachment、LearningEvent 类型 |
| `frontend/src/pages/*` | 各页面 P0/P1 行为与状态修复 |
| `deploy/nginx/default.conf` | 静态站点、`/api` 反向代理、安全头、上传大小 |
| `frontend/Dockerfile` | Vite 构建并产出 Nginx 静态镜像 |
| `backend/Dockerfile` | FastAPI 生产镜像 |
| `docker-compose.yml` | 私有 Web 单机部署、卷、健康检查 |
| `.dockerignore` | 排除虚拟环境、前端依赖、运行数据与密钥，缩小构建上下文 |
| `.env.example` | 可公开提交的运行时配置样例 |
| `docs/DEPLOYMENT.md` | 本地、私有 Web、备份和升级说明 |
| `docs/PRODUCT_AUDIT.md` | 逐页验收矩阵与遗留 P2 清单 |

## 2. 阶段 A：基线与 Web 运行边界

### Task 1: 固化运行模式和生产配置

**Files:**

- Modify: `backend/core/config.py`
- Modify: `backend/main.py`
- Create: `.env.example`
- Test: `backend/tests/test_config.py`

- [ ] **Step 1: 写失败测试，确保 Web 模式不用 `%APPDATA%`。**

```python
async def test_web_mode_uses_explicit_data_dir(monkeypatch, tmp_path):
    monkeypatch.setenv("CORTEX_APP_ENV", "web_private")
    monkeypatch.setenv("CORTEX_DATA_DIR", str(tmp_path / "cortex-data"))
    from core.config import Settings

    settings = Settings()
    assert settings.app_env == "web_private"
    assert settings.data_dir == tmp_path / "cortex-data"
```

- [ ] **Step 2: 运行失败测试。**

Run: `backend\.venv\Scripts\python.exe -m pytest backend/tests/test_config.py -q`  
Expected: FAIL，`Settings` 尚未约束 `app_env`。

- [ ] **Step 3: 在 `Settings` 中加入受限模式与 Web 默认值。**

```python
from typing import Literal

class Settings(BaseSettings):
    app_env: Literal["desktop", "web_private", "test"] = "desktop"
    data_dir: Path = _default_data_dir()
    cors_origins: str = "http://localhost:5175,http://127.0.0.1:5175"
    max_upload_bytes: int = 10 * 1024 * 1024
```

在 `ensure_dirs()` 前增加：当 `app_env == "web_private"` 且 `CORTEX_DATA_DIR` 未设置时，抛出启动错误；不能悄悄回退到容器内 `APPDATA`。

- [ ] **Step 4: 更新健康接口。**

`GET /api/health` 返回：

```json
{"status":"ok","app":"Cortex","environment":"web_private"}
```

- [ ] **Step 5: 添加 `.env.example`。**

```dotenv
CORTEX_APP_ENV=web_private
CORTEX_DATA_DIR=/app/data
CORTEX_CORS_ORIGINS=http://localhost:8080
CORTEX_LOG_LEVEL=INFO
CORTEX_TOKEN_BUDGET=50000
```

- [ ] **Step 6: 运行验证。**

Run: `backend\.venv\Scripts\python.exe -m pytest backend/tests/test_config.py backend/tests/test_health.py -q`  
Expected: PASS。

- [ ] **Step 7: 检查点。**

输出变更文件、测试结果和新增环境变量；不执行 Git commit。

### Task 2: 私有 Web Docker Compose 部署

**Files:**

- Create: `backend/Dockerfile`
- Create: `frontend/Dockerfile`
- Create: `deploy/nginx/default.conf`
- Create: `docker-compose.yml`
- Create: `.dockerignore`
- Create: `docs/DEPLOYMENT.md`

- [ ] **Step 1: 创建后端生产镜像。**

```dockerfile
FROM python:3.12-slim
WORKDIR /app
COPY backend/pyproject.toml backend/uv.lock ./
RUN pip install --no-cache-dir uv && uv sync --frozen --no-dev
COPY backend ./
ENV PATH="/app/.venv/bin:$PATH"
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]
```

- [ ] **Step 2: 创建前端构建和 Nginx 镜像。**

```dockerfile
FROM node:22-alpine AS build
WORKDIR /app
COPY frontend/package*.json ./
RUN npm ci
COPY frontend ./
RUN npm run build

FROM nginx:1.27-alpine
COPY deploy/nginx/default.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/dist /usr/share/nginx/html
```

- [ ] **Step 3: 配置 Nginx；后端不映射宿主机端口。**

```nginx
server {
  listen 80;
  server_name _;
  client_max_body_size 10m;
  add_header X-Content-Type-Options nosniff always;
  add_header X-Frame-Options DENY always;
  add_header Referrer-Policy strict-origin-when-cross-origin always;
  location /api/ {
    proxy_pass http://backend:8000;
    proxy_http_version 1.1;
    proxy_set_header Host $host;
    proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
    proxy_read_timeout 120s;
  }
  location / { try_files $uri $uri/ /index.html; }
}
```

- [ ] **Step 4: 创建 Compose 编排与数据卷。**

```yaml
services:
  backend:
    build: { context: ., dockerfile: backend/Dockerfile }
    env_file: .env
    volumes: ["cortex_data:/app/data"]
    healthcheck:
      test: ["CMD", "python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/health')"]
      interval: 20s
      timeout: 5s
      retries: 5
  web:
    build: { context: ., dockerfile: frontend/Dockerfile }
    depends_on:
      backend: { condition: service_healthy }
    ports: ["8080:80"]
volumes:
  cortex_data:
```

- [ ] **Step 5: 创建 Docker 构建忽略规则。**

```gitignore
backend/.venv
frontend/node_modules
.runtime-data
.runtime-logs
**/__pycache__
**/.pytest_cache
.env
.git
```

- [ ] **Step 6: 编写部署文档。**

文档必须包含：`cp .env.example .env`、`docker compose up --build -d`、健康检查、`docker compose down` 不删除卷、`docker compose down -v` 会永久删除数据的警告、备份 `/app/data` 的方法，以及“必须放在身份网关之后”的红线。

- [ ] **Step 7: 构建并启动。**

Run: `docker compose up --build -d`  
Expected: `web` 和 `backend` 均为 running/healthy。

- [ ] **Step 8: 验证公开表面。**

Run: `Invoke-WebRequest http://127.0.0.1:8080/api/health`  
Expected: HTTP 200；宿主机 `8000` 不存在 LISTEN 状态。

- [ ] **Step 9: 检查点。**

记录镜像 tag、健康检查和卷名；不执行 Git commit。

## 3. 阶段 B：布局与移动端

### Task 3: 固定三栏和独立滚动容器

**Files:**

- Modify: `frontend/src/App.css`
- Modify: `frontend/src/components/layout/AppShell.tsx`

- [ ] **Step 1: 写布局验收场景。**

在 `docs/PRODUCT_AUDIT.md` 写入：1440px 时左栏、右栏不随主内容滚动；主内容高度超过视口时只有 `.ow-content` 产生纵向滚动条。

- [ ] **Step 2: 将 Shell 改为受限高度 grid。**

```css
.ow-shell {
  display: grid;
  grid-template-columns: auto minmax(0, 1fr) auto;
  height: 100dvh;
  min-height: 0;
  overflow: hidden;
}
.ow-desktop-sidebar, .ow-workbench { height: 100dvh; min-height: 0; }
.ow-main { min-height: 0; overflow: hidden; }
.ow-content { min-height: 0; overflow-y: auto; overscroll-behavior: contain; }
.ow-workbench { display: flex; flex-direction: column; }
.ow-workbench__body { min-height: 0; flex: 1; overflow-y: auto; }
```

- [ ] **Step 3: 让顶栏在主滚动区固定。**

```css
.ow-topbar {
  position: sticky;
  top: 0;
  z-index: 20;
  flex: 0 0 56px;
}
```

- [ ] **Step 4: 验证桌面布局。**

Run: `npm --prefix frontend run build`  
Expected: TypeScript 与 Vite 构建成功。

- [ ] **Step 5: 浏览器人工验证。**

在 Dashboard、Materials、Agent Studio 三页滚动到页面底部，确认左栏与右栏位置不变、主内容正常滚动、侧栏内部列表仍可滚动。

### Task 4: 移动端抽屉、内容密度与可访问性

**Files:**

- Modify: `frontend/src/App.css`
- Modify: `frontend/src/components/layout/AppShell.tsx`
- Modify: `frontend/src/components/layout/RightPanel.tsx`
- Modify: `frontend/src/components/ChatBox.tsx`

- [ ] **Step 1: 定义移动断点。**

```css
@media (max-width: 720px) {
  .ow-shell { display: block; height: auto; min-height: 100dvh; overflow: visible; }
  .ow-main { overflow: visible; }
  .ow-content { overflow: visible; }
  .ow-desktop-sidebar { display: none; }
  .ow-topbar__usage, .ow-live-status { display: none; }
  .ow-content__inner { padding: 16px 14px 88px; }
}
```

- [ ] **Step 2: 将右侧工作台转换为移动抽屉。**

```css
@media (max-width: 900px) {
  .ow-workbench--open {
    position: fixed;
    inset: auto 0 0;
    z-index: 60;
    width: 100%;
    max-height: min(78dvh, 620px);
    border: 1px solid var(--border);
    border-radius: 18px 18px 0 0;
  }
}
```

同时在 `AppShell` 渲染右侧抽屉的 backdrop，点击、Escape 和关闭按钮均能关闭。

- [ ] **Step 3: 改造 Chat 输入区。**

```css
@media (max-width: 720px) {
  .chat-panel--page { min-height: calc(100dvh - 72px); }
  .chat-panel__head { align-items: flex-start; gap: 10px; }
  .chat-panel__context { display: none; }
  .chat-panel--page .chat-panel__input {
    padding-bottom: calc(10px + env(safe-area-inset-bottom));
  }
}
```

- [ ] **Step 4: 逐尺寸验证。**

在 320、375、768、1024、1440px 下验证：无 `document.documentElement.scrollWidth > window.innerWidth`、导航可打开关闭、焦点不会落在关闭的抽屉内部、所有无文本图标按钮有 `aria-label`。

## 4. 阶段 C：Chat 作为产品入口

### Task 5: 会话自动标题、重命名与删除

**Files:**

- Modify: `backend/schemas/chat.py`
- Modify: `backend/routers/conversations.py`
- Modify: `backend/tests/test_conversations.py`
- Modify: `frontend/src/components/ChatBox.tsx`
- Modify: `frontend/src/types.ts`

- [ ] **Step 1: 写后端失败测试。**

```python
async def test_first_message_sets_title_and_title_can_be_renamed(client, monkeypatch):
    from tests.fakes import FakeLLMClient
    import routers.conversations as router
    monkeypatch.setattr(router, "LLMClient", FakeLLMClient)
    await _setup_provider(client)
    conv_id = await _create_conv(client)

    await client.post(f"/api/conversations/{conv_id}/chat", json={"content": "解释 asyncio TaskGroup 的取消传播"})
    detail = (await client.get(f"/api/conversations/{conv_id}")).json()
    assert detail["conversation"]["title"] == "解释 asyncio TaskGroup 的取消传播"

    renamed = await client.patch(f"/api/conversations/{conv_id}", json={"title": "TaskGroup 取消"})
    assert renamed.json()["conversation"]["title"] == "TaskGroup 取消"
```

- [ ] **Step 2: 增加 DTO 与标题规范函数。**

```python
class ConversationUpdate(BaseModel):
    title: str = Field(min_length=1, max_length=128)

def derive_conversation_title(content: str) -> str:
    normalized = " ".join(content.split())
    return normalized[:32].rstrip("，。；：,.!！?？") or "新对话"
```

- [ ] **Step 3: 在写入首条用户消息后更新默认标题。**

仅当 `conv.title == "新对话"` 且会话此前没有用户消息时更新；用户手动重命名后绝不覆盖。

- [ ] **Step 4: 实现 PATCH 接口。**

```python
@router.patch("/{conversation_id}")
async def update_conversation(conversation_id: int, body: ConversationUpdate, db: AsyncSession = Depends(get_db)):
    conv = await db.get(Conversation, conversation_id)
    if conv is None:
        raise NotFoundError("会话不存在")
    conv.title = " ".join(body.title.split())
    await db.commit()
    await db.refresh(conv)
    return {"conversation": serialize_conversation(conv)}
```

- [ ] **Step 5: 在 ChatBox 增加会话操作菜单。**

每个会话 chip 使用按钮组：选择、重命名、删除。删除弹出确认 Dialog，文案必须包含会话标题、删除不可恢复、取消/删除两个动作。删除当前会话后按顺序选择：最近剩余会话；没有则新建空会话。

- [ ] **Step 6: 测试和验收。**

Run: `backend\.venv\Scripts\python.exe -m pytest backend/tests/test_conversations.py -q`  
Expected: PASS；浏览器中标题刷新后仍存在，删除后不会再出现在列表。

### Task 6: 可持久化的会话附件

**Files:**

- Modify: `backend/models/conversation.py`
- Modify: `backend/models/__init__.py`
- Modify: `backend/core/migrations.py`
- Modify: `backend/schemas/chat.py`
- Create: `backend/services/conversation_attachments.py`
- Modify: `backend/routers/conversations.py`
- Modify: `backend/tests/test_conversations.py`
- Modify: `frontend/src/api.ts`
- Modify: `frontend/src/components/ChatBox.tsx`
- Modify: `frontend/src/App.css`

- [ ] **Step 1: 为附件写失败测试。**

```python
async def test_conversation_attachment_is_saved_and_injected(client, monkeypatch):
    import routers.conversations as router
    from tests.fakes import FakeLLMClient
    captured: list[dict] = []

    class CapturingLLM(FakeLLMClient):
        async def stream_chat(self, messages):
            captured.extend(messages)
            async for item in super().stream_chat(messages):
                yield item

    monkeypatch.setattr(router, "LLMClient", CapturingLLM)
    await _setup_provider(client)
    conv_id = await _create_conv(client)

    uploaded = await client.post(
        f"/api/conversations/{conv_id}/attachments",
        files={"file": ("notes.md", b"TaskGroup 会在退出时等待子任务。", "text/markdown")},
    )
    attachment_id = uploaded.json()["attachment"]["id"]
    response = await client.post(
        f"/api/conversations/{conv_id}/chat",
        json={"content": "总结附件", "attachment_ids": [attachment_id]},
    )
    assert response.status_code == 200
    assert "TaskGroup 会在退出时等待子任务" in captured[0]["content"]
```

- [ ] **Step 2: 增加 ORM 与 v2 迁移。**

```python
class ConversationAttachment(Base):
    __tablename__ = "conversation_attachments"
    id: Mapped[int] = mapped_column(primary_key=True)
    conversation_id: Mapped[int] = mapped_column(ForeignKey("conversations.id", ondelete="CASCADE"), index=True)
    material_id: Mapped[int] = mapped_column(ForeignKey("materials.id"), index=True)
    display_name: Mapped[str] = mapped_column(String(256))
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
```

`_migration_v2()` 创建表与 `(conversation_id, material_id)` 唯一索引；`ensure_schema()` 顺序执行 v1、v2，不修改已应用版本。

- [ ] **Step 3: 抽取文件解析服务。**

将 `routers/materials.py` 的 PDF/TXT/MD 解析、10MB 限制和 content hash 去重提取为：

```python
async def import_upload_as_material(file: UploadFile, topic: str, db: AsyncSession) -> tuple[Material, bool, str]: ...
```

Materials 路由与 Conversations 路由都调用此函数；禁止复制两份解析逻辑。

- [ ] **Step 4: 实现附件 API。**

```text
POST   /api/conversations/{id}/attachments     multipart file
GET    /api/conversations/{id}/attachments
DELETE /api/conversations/{id}/attachments/{attachment_id}
```

`POST` 返回：

```json
{"attachment":{"id":7,"material_id":12,"name":"notes.md","chars":24}}
```

- [ ] **Step 5: 将附件注入当前轮上下文。**

`ChatRequest` 增加 `attachment_ids: list[int] = Field(default_factory=list, max_length=5)`。仅加载属于当前会话的附件；每份最多注入 4000 字符，总预算受 `trim_to_budget()` 约束。任何不属于当前会话的 attachment id 返回 404，不能跨会话读取。

- [ ] **Step 6: 实现前端上传与附件条。**

在 Chat 输入区添加 Paperclip 按钮和隐藏 `input[type=file]`；仅接受 `.pdf,.txt,.md`。上传期间禁用发送，完成后显示可删除的附件 chip。请求体带当前附件 id；发送成功后仍保留会话附件，切换会话时从 `GET /attachments` 重新加载。

- [ ] **Step 7: 验证。**

Run: `backend\.venv\Scripts\python.exe -m pytest backend/tests/test_conversations.py backend/tests/test_materials.py -q`  
Expected: PASS。手动验证 PDF、TXT、MD、超过 10MB、空文本、跨会话 attachment id。

## 5. 阶段 D：演示数据与逐页产品修复

### Task 7: 幂等演示数据与清理命令

**Files:**

- Create: `backend/scripts/seed_demo.py`
- Create: `backend/tests/test_seed_demo.py`

- [ ] **Step 1: 写幂等测试。**

```python
async def test_seed_demo_is_idempotent_and_clearable(tmp_path, monkeypatch):
    monkeypatch.setenv("CORTEX_DATA_DIR", str(tmp_path))
    from scripts.seed_demo import clear_demo, seed_demo

    first = await seed_demo()
    second = await seed_demo()
    assert first["targets"] == 1
    assert second["created"] == 0
    cleared = await clear_demo()
    assert cleared["targets"] == 1
```

- [ ] **Step 2: 使用稳定唯一标识，不猜测真实数据。**

```python
DEMO_PREFIX = "[demo:cortex-v1]"
```

所有演示实体的标题前缀为该值；清理命令只删除前缀匹配的数据和关联附件，不匹配的真实数据绝不删除。

- [ ] **Step 3: 插入固定演示场景。**

```text
目标：Python AI Agent 应用开发秋招
计划：FastAPI 异步、RAG、LangGraph 三个阶段
任务：10 条（含 2 条 done、2 条 overdue）
知识主题：FastAPI、asyncio、RAG、LangGraph、MCP
复习卡：8 张（含 3 张 due）
资料：3 份（Markdown、TXT、生成资料）
对话：3 条，各含 user/assistant 消息
盲区：2 条，各带至少 3 个证据
使用记录：7 天
```

- [ ] **Step 4: 提供命令行接口。**

```powershell
backend\.venv\Scripts\python.exe backend\scripts\seed_demo.py seed
backend\.venv\Scripts\python.exe backend\scripts\seed_demo.py clear
```

- [ ] **Step 5: 验证。**

Run: `backend\.venv\Scripts\python.exe -m pytest backend/tests/test_seed_demo.py -q`  
Expected: PASS。

### Task 8: 逐页 P0/P1 产品验收矩阵

**Files:**

- Create: `docs/PRODUCT_AUDIT.md`
- Modify: `frontend/src/pages/Dashboard.tsx`
- Modify: `frontend/src/pages/Tasks.tsx`
- Modify: `frontend/src/pages/Roadmap.tsx`
- Modify: `frontend/src/pages/Quiz.tsx`
- Modify: `frontend/src/pages/Revision.tsx`
- Modify: `frontend/src/pages/Feynman.tsx`
- Modify: `frontend/src/pages/Materials.tsx`
- Modify: `frontend/src/pages/Insights.tsx`
- Modify: `frontend/src/pages/AgentStudio.tsx`
- Modify: `frontend/src/pages/Settings.tsx`

- [ ] **Step 1: 创建审查表；每一行必须有用户任务、失败路径、状态、验收。**

| 页面 | 用户任务 | P0/P1 修复 | 验收 |
|---|---|---|---|
| Dashboard | 知道现在做什么 | 主 CTA 指向第一条未完成或逾期任务 | 有任务时 CTA 不指向泛化页面 |
| Tasks | 推进或调整今日任务 | 增加“延期到明天”和失败后的恢复提示 | 完成/延期刷新后状态一致 |
| Roadmap | 将目标变成行动 | 阶段任务一键加入今日任务 | 不产生重复任务 |
| Quiz | 错题后补救 | 结果页链接到弱项与下一步复习 | 错题有明确去向 |
| Revision | 完成到期复习 | 结束状态显示下一次到期和继续动作 | 无卡片时不显示空白 |
| Feynman | 解释后补缺 | 结果可生成资料或迁移探针 | 结果不会停在分数 |
| Materials | 信任和使用资料 | 文件、来源、被引用位置可见 | 删除/纠错有确认和反馈 |
| Insights | 相信盲区结论 | 显示证据数、置信度、最近更新 | 无证据不显示“稳定盲区” |
| Agent Studio | 理解系统在做什么 | 展示学习循环阶段与待确认提案 | 不要求用户理解 Worker 名称 |
| Settings | 安全配置模型 | Web 模式说明、导出与数据目录状态 | 不展示/回传完整 API Key |

- [ ] **Step 2: 按矩阵逐页实现 P0/P1。**

每个页面新增一个可恢复的错误态、一个空态和一个完成后下一步 CTA；禁止只增加视觉卡片而不增加可执行动作。

- [ ] **Step 3: 逐页人工验收。**

使用演示数据逐页走完表格中的用户任务；记录截图、实际结果和未通过项到 `docs/PRODUCT_AUDIT.md`。

## 6. 阶段 E：与 cr-agent 不同的事件驱动多 Agent 内核

### Task 9: 建立学习事件与证据账本

**Files:**

- Create: `backend/models/learning_event.py`
- Modify: `backend/models/__init__.py`
- Modify: `backend/core/migrations.py`
- Create: `backend/schemas/learning.py`
- Create: `backend/services/learning/event_bus.py`
- Create: `backend/services/learning/evidence.py`
- Create: `backend/routers/learning.py`
- Modify: `backend/main.py`
- Create: `backend/tests/test_learning_events.py`

- [ ] **Step 1: 写事件不可变性测试。**

```python
async def test_quiz_event_creates_linked_evidence(client):
    event = await client.post("/api/learning/events", json={
        "event_type": "quiz.completed",
        "aggregate_type": "quiz_attempt",
        "aggregate_id": "42",
        "payload": {"topic": "asyncio", "score": 0.4},
    })
    assert event.status_code == 201
    evidence = await client.get(f"/api/learning/events/{event.json()['id']}/evidence")
    assert evidence.json()["items"][0]["kind"] == "assessment_result"
```

- [ ] **Step 2: 定义稳定事件契约。**

```python
class LearningEvent(Base):
    __tablename__ = "learning_events"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    event_type: Mapped[str] = mapped_column(String(64), index=True)
    aggregate_type: Mapped[str] = mapped_column(String(64), index=True)
    aggregate_id: Mapped[str] = mapped_column(String(64), index=True)
    payload_json: Mapped[str] = mapped_column(Text)
    caused_by: Mapped[str] = mapped_column(String(64), default="user")
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
```

事件名固定为：`quiz.completed`、`review.rated`、`feynman.evaluated`、`material.imported`、`task.completed`、`intervention.confirmed`。禁止 Agent 自行发明事件名。

- [ ] **Step 3: 实现同步 EventBus。**

```python
Subscriber = Callable[[AsyncSession, LearningEvent], Awaitable[None]]

class EventBus:
    def subscribe(self, event_type: str, subscriber: Subscriber) -> None: ...
    async def publish(self, db: AsyncSession, event: LearningEvent) -> None: ...
```

V1 只在同一请求内同步分派；不引入 RabbitMQ。订阅者异常记录为事件处理失败，不回滚原始学习行为。

- [ ] **Step 4: 让现有动作发布事件。**

Quiz、Revision、Feynman、Materials、Tasks 成功提交后调用 `publish()`；先保持原返回体不变，再异步或同步生成证据记录。

- [ ] **Step 5: 验证。**

Run: `backend\.venv\Scripts\python.exe -m pytest backend/tests/test_learning_events.py backend/tests/test_quiz_grader.py backend/tests/test_revision.py -q`  
Expected: PASS。

### Task 10: 学习状态和确定性策略引擎

**Files:**

- Create: `backend/services/learning/state.py`
- Create: `backend/services/learning/policy.py`
- Create: `backend/models/intervention.py`
- Modify: `backend/core/migrations.py`
- Modify: `backend/routers/learning.py`
- Create: `backend/tests/test_learning_policy.py`

- [ ] **Step 1: 写策略测试；规则不依赖 LLM。**

```python
async def test_low_confidence_repeated_errors_propose_transfer_probe(db):
    state = LearningState(topic="asyncio", mastery=0.42, error_streak=3, confidence=0.82)
    proposal = propose_intervention(state)
    assert proposal.kind == "transfer_probe"
    assert proposal.requires_user_confirmation is True
```

- [ ] **Step 2: 定义策略输入输出。**

```python
@dataclass(frozen=True)
class LearningStateSnapshot:
    topic: str
    mastery: float
    due_reviews: int
    error_streak: int
    confidence: float

def propose_intervention(state: LearningStateSnapshot) -> InterventionDecision:
    if state.error_streak >= 3 and state.confidence >= 0.75:
        return InterventionDecision("transfer_probe", True, "repeated_error")
    if state.due_reviews > 0:
        return InterventionDecision("review", False, "due_review")
    return InterventionDecision("practice", False, "next_step")
```

- [ ] **Step 3: 持久化提案，禁止直接执行。**

`InterventionProposal` 包含 `event_id`、`kind`、`rationale`、`status(draft|approved|rejected|executed)`、`requires_user_confirmation`。只有用户调用 `POST /api/learning/interventions/{id}/approve` 后，Practice/Resource/Coach Agent 才被允许生成内容。

- [ ] **Step 4: 验证策略链路。**

Run: `backend\.venv\Scripts\python.exe -m pytest backend/tests/test_learning_policy.py -q`  
Expected: PASS，且同一事件重复投递不产生重复提案。

### Task 11: 将现有 Agent 收束为 Capability Agent

**Files:**

- Modify: `backend/services/agent/graph.py`
- Modify: `backend/services/agent/roles.py`
- Modify: `backend/services/agent/workers/registry.py`
- Create: `backend/services/learning/capabilities.py`
- Modify: `backend/services/agent/runner.py`
- Modify: `backend/tests/test_agent_roles.py`

- [ ] **Step 1: 定义能力接口；不暴露数据库 Session。**

```python
class LearningCapability(Protocol):
    name: str
    async def propose(self, context: CapabilityContext) -> CapabilityProposal: ...
```

`CapabilityContext` 只包含用户请求、已批准的学习状态快照、证据摘要、预算和允许工具。没有 ORM 对象、API Key 或任意写数据库能力。

- [ ] **Step 2: 映射现有 Worker。**

```text
Researcher    → resource_research
Planner       → curriculum_proposal
PatternMiner  → evidence_classification
MasteryJudge  → assessment_interpretation
MetaCoach     → coaching_copy
Vault         → export_preparation
Stats         → progress_summary
```

- [ ] **Step 3: 替换主入口语义。**

`Agent Studio` 的主状态改为：`Collecting evidence → Updating state → Proposing intervention → Awaiting approval → Executing approved capability`。不再把 Worker 扇出和模型思考过程当作用户主界面。

- [ ] **Step 4: 引入受限 Handoff，仅用于 Chat。**

Handoff 允许：`coach → resource_research → coach`、`coach → curriculum_proposal → coach`。每条 handoff 最大 2 次；没有继续条件时返回 coach；禁止 capability 之间无限转交。

- [ ] **Step 5: 验证。**

Run: `backend\.venv\Scripts\python.exe -m pytest backend/tests/test_agent_roles.py backend/tests/test_agent_runner.py -q`  
Expected: PASS；测试断言 Capability 无法从 context 访问数据库会话。

## 7. 阶段 F：整体验证、发布和回滚

### Task 12: 完整回归与发布门禁

**Files:**

- Modify: `README.md`
- Modify: `docs/DEPLOYMENT.md`
- Modify: `docs/PRODUCT_AUDIT.md`

- [ ] **Step 1: 运行后端完整测试。**

Run: `backend\.venv\Scripts\python.exe -m pytest backend/tests -q`  
Expected: 0 failed。

- [ ] **Step 2: 运行前端生产构建。**

Run: `npm --prefix frontend run build`  
Expected: exit code 0，无 TypeScript error。

- [ ] **Step 3: 验证私有 Web 容器。**

Run: `docker compose up --build -d`  
Expected: `docker compose ps` 中 backend health 为 healthy，web 为 running。

- [ ] **Step 4: 验证核心用户路径。**

```text
1. seed 演示数据
2. 浏览器打开 /，上传 Markdown 附件，发送问题
3. 确认首条消息自动标题
4. 重命名会话、刷新页面、删除会话
5. 在 375px 打开导航与工作台，完成一条任务
6. 完成自测或费曼解释，确认学习事件和干预提案出现
7. 关闭并重启 Compose，确认数据仍存在
```

- [ ] **Step 5: 发布前安全门禁。**

必须全部为真：

```text
[ ] backend:8000 未映射到宿主机
[ ] .env 未被 Git 跟踪
[ ] README 明确“仅私有网络/身份网关后部署”
[ ] 数据卷已备份
[ ] 没有将完整 API Key 放入前端 bundle 或日志
[ ] 无认证公网部署仍被标为不支持
```

- [ ] **Step 6: 回滚方案。**

前端问题：回退 Nginx 镜像到前一个 tag。  
后端 schema 问题：先停止服务、备份 `cortex_data` 卷、恢复上一镜像；所有 v2/v3 migration 只能新增表/列/索引，禁止破坏性迁移。  
演示数据问题：运行 `seed_demo.py clear`；绝不使用宽泛 SQL 删除。

- [ ] **Step 7: 最终检查点。**

输出：测试结果、镜像 tag、已完成产品验收项、遗留 P2 项、备份位置。仅在用户明确要求后再执行 Git commit。

## 8. 实施顺序与依赖

```mermaid
flowchart TD
  A[Task 1 配置边界] --> B[Task 2 私有 Web 部署]
  A --> C[Task 3 固定三栏]
  C --> D[Task 4 移动端]
  A --> E[Task 5 会话生命周期]
  E --> F[Task 6 会话附件]
  A --> G[Task 7 演示数据]
  G --> H[Task 8 产品验收]
  A --> I[Task 9 事件账本]
  I --> J[Task 10 策略引擎]
  J --> K[Task 11 Capability Agent]
  B --> L[Task 12 发布门禁]
  D --> L
  F --> L
  H --> L
  K --> L
```

## 9. 架构验收：与 cr-agent 的明确边界

| 项目 | `cr-agent` | Cortex 改造后 |
|---|---|---|
| 主模式 | Supervisor-Worker 并行审查 | Event-driven Blackboard 学习闭环 |
| 数据流 | 输入 → Worker 结果 → 聚合报告 | 事件 → 证据 → 状态 → 策略 → 干预 |
| Agent 权限 | 执行/回传任务结果 | 只能提交 `CapabilityProposal` |
| 状态写入 | 任务执行过程 | 仅确定性 State/Policy 模块可写 |
| 用户价值 | 一次代码审查质量 | 长期掌握度和行为改变 |
| 评估指标 | 覆盖率、准确率、溯源 | 干预采纳率、复习完成率、迁移提升、盲区纠正率 |

## 10. 计划自检

- 用户提出的移动端、固定双侧栏、Chat 上传/删除/标题、测试数据、逐页审查、Web 部署和多 Agent 差异化架构均有对应 Task。
- 生产部署默认是私有 Web；无认证多用户 SaaS 被显式排除，避免错误上线。
- 事件、证据、状态、策略、Agent 能力的写权限边界已定义。
- 每个阶段都有测试、命令、预期结果和回滚路径。
- 计划不要求自动 Git commit，符合当前仓库操作约束。
