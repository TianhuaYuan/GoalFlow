# Cortex 项目规范

本地 AI 学习规划工具（FastAPI + SQLAlchemy async + SQLite + ChromaDB 后端；React 19 + TS + Vite 前端）。产品核心决策见 `C:\Users\Tianhua\.claude\plans\refactored-herding-honey.md`。

## 复用优先（最高优先级，所有开发必须遵守）

**任何功能实现或升级，先查 vendor/ 深读报告找可直接复制的代码/算法/架构，不自研重写。** 完整索引见 [docs/vendor-deep-dive.md](docs/vendor-deep-dive.md)。

1. **先查报告**：新功能/升级 → 查 `docs/vendor-deep-dive.md` 对应类别（M1 LLM / M5 对话 / 压缩 / Agent 编排 / 用量 / 学习算法 / 导出 / 前端）→ 有来源则复制/移植
2. **同语言直接复制**：Python 项目（cr-agent、Feynman-Loop、py-fsrs）直接复制 + 适配
3. **跨语言移植**：TS/Go/Rust（lobe-chat / cline / anything-llm / cherry-studio / NextChat / scry / tutor-mcp）照搬成熟设计，标注来源
4. **已有服务 = 业务逻辑**：Agent/编排层包现有 `services/` 函数，不重写业务
5. **标注来源**：复制/移植代码在 docstring 写明来源（沿用"精简自 X"惯例）
6. **新 vendor 先深读**：集成新 GitHub 项目前，先深读提取可复用代码再动手

## 关键架构决策（勿回退）

- **确定性内核 + LLM 外壳**：调度/门控/掌握度/FSRS 走确定性代码（tutor-mcp BKTUpdate / adaptive.py / fsrs_service.py），LLM 只做内容生成与评估
- **证据化评分**：LLM 只出得分点带 `quote`，代码校验 `verify_quotes` 找不到降级 0 分 + `evidence_failures`
- **统一 LLM 抽象**：`services/llm/client.py` AsyncOpenAI 单 client 覆盖所有 provider，含 with_retry + CircuitBreaker
- **本地数据主权**：数据全在 `%APPDATA%/CareerCoach/`，无认证，BYOK

## 运行与验证

```bash
cd backend && uv run uvicorn main:app --host 127.0.0.1 --port 8000   # 后端
cd frontend && npm run dev                                          # 前端 http://localhost:5173
cd backend && uv run pytest                                         # 测试（55 全绿基线）
cd backend && PYTHONIOENCODING=utf-8 uv run python scripts/smoke.py # 端到端冒烟
```

- Windows 控制台默认 GBK：打印 emoji/中文用 `PYTHONIOENCODING=utf-8`
- pytest 全量约 40s（chromadb 拖慢首次），关键节点跑
- 前端严格 TS（noUnusedLocals/Parameters）：新组件避免未用变量

## Git

- commit/push 需明确指令；红线 git 操作（force/rebase/reset --hard/clean -fd）二次确认
- 提交前给结构化摘要（分支、文件、变更概要、提交信息草稿）
