# Cortex 项目规范

> 更新于 2026-08-13。运行命令与数字基于最新源码（后端端口 **8087**、前端 **5175**、测试 **187 用例**）。

---

## 1. 复用优先（最高优先级）

- 新功能先查 `docs/vendor-deep-dive.md` 找可复制代码，**不自研重写**。
- 同语言直接复制（cr-agent、Feynman-Loop、py-fsrs）；跨语言移植标注来源（lobe-chat / cline / anything-llm / cherry-studio / NextChat / scry / tutor-mcp / obsidian-knowledge-agent）。
- 复用前核查 License（lobe-chat 是 LobeHub Community License 非纯 MIT；Open WebUI 品牌保留许可禁止直接复制前端）。

## 2. 关键架构决策（勿回退）

1. **确定性内核 + LLM 外壳**：LLM 只产提案/内容，状态变更与干预由确定性代码控制（policy.py / adaptive.py / bkt.py）。
2. **证据化评分**：LLM 出得分点 + 逐字引用，代码算分；`verify_quotes` 找不到引用降级 0 分（防放水）。
3. **统一 LLM 抽象**：`services/llm/client.py` 单 AsyncOpenAI client + `with_retry` + CircuitBreaker；provider 从表取 active，无则走确定性 fallback。
4. **本地数据主权**：`%APPDATA%/CareerCoach/`、BYOK、无认证（desktop）；web_private 才启用 JWT/SSRF 防护。
5. **DB 即事实源**：Agent 事件落库（AgentEvent），SSE 增量回放，不把流式状态放内存。
6. **LangGraph 是执行适配器**：业务状态（Task/Mastery/Policy）不经 LangGraph checkpoint 决定，真相源是事件/证据账本。
7. **不做公开 SaaS**：无计费/开放注册；保留 User/Workspace/Membership 数据模型供私有部署。

## 3. 运行命令

```bash
# 后端（默认 desktop，SQLite+WAL）
cd backend
uvicorn main:app --port 8087 --reload
# 或 uv run uvicorn main:app --port 8087 --reload

# 前端
cd frontend
npm run dev        # Vite dev server :5175，/api 代理到 127.0.0.1:8087

# 测试
cd backend
uv run pytest                  # 全量 187 用例
uv run pytest tests/test_bkt.py -v
uv run python scripts/smoke.py # 冒烟

# web_private（需真实 secret + data dir）
CORTEX_APP_ENV=web_private CORTEX_DATA_DIR=... CORTEX_AUTH_SECRET=... uvicorn main:app --port 8087
```

> Windows GBK 控制台中文输出乱码时：`PYTHONIOENCODING=utf-8` 前缀。

## 4. 前端规范

- 严格 TypeScript（`noUnusedLocals` / `noUnusedParameters`，`npm run typecheck`）。
- 无全局状态库：页面级 `useState` + 一次性 `api.get` 加载；SSE 走 `api.ts consumeSSE`（双协议兼容）。
- recharts 不解析 CSS var()：SVG 颜色用 `useCssVar('--chart-1')` 运行时注入。
- 新组件尽量复用 `components/layout/ProductPrimitives.tsx`（Section/MetricStrip/EmptyState/ErrorState）。

## 5. Git 约定

- `commit` / `push` 不自动执行，需明确指令。
- commit 前提供结构化摘要（分支、文件列表、变更概要、提交信息草稿）。
- 红线操作（`push --force` / `rebase` / `reset --hard` / `clean -fd`）二次确认。
- 提交前排除 `.runtime-logs/` 与 `tsconfig.*.tsbuildinfo`。
