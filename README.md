# Cortex

本地优先的 AI 学习与面试教练。自测、模拟面试、复习调度都沉淀成可追溯的证据，用来识别跨概念的认知盲区，再生成下一步该练什么。

## 为什么是本地优先

市面上的学习工具要么单向喂资料（学完就忘），要么数据锁在云端（换平台就归零）。Cortex 的做法：

1. **数据在自己的机器上**。所有数据落在本地目录（Windows 下是 `%APPDATA%/CareerCoach/`），可以导出成 Obsidian 库或备份 zip。
2. **确定性逻辑 + LLM 做内容**。掌握度、复习调度、门控这些涉及"算得准不准"的逻辑用确定性代码写死；LLM 只负责出题、评分、生成提案这类内容性工作，不直接改状态。即使没配 LLM key，核心功能也能降级用。
3. **一切以证据为准**。每次学习动作记一个事件 → 进证据账本 → 投影出当前状态 → 策略引擎算下一步 → 生成干预提案 → 你确认 → 变成任务。不凭感觉推进。

## 功能

| 模块 | 做什么 |
|---|---|
| 目标与路线 | 定目标 → 自动调研 → 生成学习计划（需要你审批）→ 拆成每日任务 |
| 自测与复习 | AI 出题、按证据判卷（防 AI 编引用放水）、BKT 算掌握度、FSRS 排复习 |
| 认知盲区 | 把错题聚类成费曼的 7 类缺口，跨概念找系统性盲区，再用迁移题复测 |
| 费曼讲回去 | 语音输入讲解，按证据评估，讲不清楚的自动排进复习 |
| 知识库 | 生成/导入资料，ChromaDB 本地向量检索（ONNX 嵌入），识别覆盖盲区 |
| 能力图谱 | 从学习计划播种主题，用 React Flow 可视化掌握度和依赖关系 |
| 模拟面试 | 自适应追问，回答留痕进证据账本 |
| 自动化 | 多 Agent 编排（计划/盲区诊断/周报/导出），SSE 实时进度，审批后执行 |
| 导出 | Obsidian 库（git diff 审批）、CSV/PDF 报告、全量备份 |

## 架构

```mermaid
flowchart LR
    subgraph Frontend[React 工作台]
        Chat[Chat SSE 对话]
        Studio[AgentStudio 自动化]
        Pages[功能页面]
        Workbench[右侧学习工作台]
    end

    subgraph Backend[FastAPI + SQLite]
        LLM[统一 LLM 抽象<br/>retry + 熔断]
        Agent[Agent 编排<br/>LangGraph: 4 intent × 7 worker]
        Runner[Agent 运行器<br/>DB 即事实源 + SSE 回放]
        Ledger[事件/证据账本<br/>21 种事件 + Outbox]
        Policy[确定性策略<br/>BKT / FSRS / 干预]
        Export[导出<br/>Obsidian / CSV / PDF]
    end

    Frontend -->|HTTP + SSE| Backend
    LLM --> Agent
    Agent --> Runner
    Runner --> Ledger
    Ledger --> Policy
    Export --> Ledger
```

学习闭环：

```mermaid
flowchart LR
    A[学习动作] --> B[LearningEvent]
    B --> C[Evidence 账本]
    C --> D[State 投影]
    D --> E[策略引擎]
    E --> F[干预提案]
    F --> G{你确认?}
    G -->|批准| H[任务 / 复习]
    H --> A
```

代码分层：

```mermaid
flowchart TB
    subgraph core[core/ 基础设施]
        config[配置] --> db[SQLAlchemy async + SQLite WAL]
        db --> mig[版本化迁移 ensure_schema]
    end
    subgraph services[services/ 业务层]
        llm[llm/ 统一 LLM 抽象]
        agent[agent/ 多 Agent 编排]
        learning[learning/ 事件闭环]
        algorithms[学习算法<br/>bkt / fsrs / mri / meta_coach]
        rag[rag/ ChromaDB 向量索引]
    end
    subgraph routers[routers/ API]
        r1[agent / conversations / quiz]
        r2[plans / targets / tasks / revision]
        r3[interview / feynman / materials]
        r4[blindspots / skills / export / stats]
    end
    core --> services
    services --> routers
```

## 快速开始

前置：Python 3.12+、Node 18+、[uv](https://docs.astral.sh/uv/)。

```bash
# 后端（127.0.0.1:8087）
cd backend
uv sync
uv run uvicorn main:app --port 8087 --reload

# 前端（127.0.0.1:5175，/api 代理到后端）
cd frontend
npm install
npm run dev
```

打开 `http://localhost:5175`。

可选：不依赖 Settings 界面的话，可复制 `.env.example` 为 `backend/.env` 用环境变量预设配置（端口、LLM Provider、token 预算等）；不配置时全部走默认值，数据落在本地目录。

首次使用：

1. Settings 里配 LLM Provider（DeepSeek/OpenAI/通义/Ollama 都行，填 key 选模型）。
2. Onboarding 填目标，比如"半年入门 AI Agent 开发"。
3. 后台自动生成计划，去 AgentStudio 审批。
4. 开始学：路线 → 自测 → 费曼 → MRI。

想先看效果，可以播种演示数据：

```bash
cd backend
uv run python -m scripts.seed_demo seed   # 播种
uv run python -m scripts.seed_demo clear  # 清理（只删带 [demo] 标识的数据）
```

## 测试

```bash
cd backend
uv run pytest                    # 177 用例
PYTHONIOENCODING=utf-8 uv run pytest -q   # Windows 中文输出乱码时加前缀

cd frontend
npm run typecheck                # 严格 TS 检查
npm test                         # vitest（11 用例）
```

## 项目结构

```text
backend/
  core/      配置、数据库、版本化迁移、熔断重试、中间件
  models/    SQLAlchemy 模型（33 张表）
  schemas/   Pydantic 契约
  routers/   24 个 API 路由
  services/  业务层（agent 编排 / learning 闭环 / 学习算法 / llm / rag）
  scripts/   冒烟、评测、演示数据
  tests/     177 用例
frontend/
  src/
    pages/     14 个页面
    components/ 组件（ChatBox / AgentStudio 工具卡 / 审批卡…）
    hooks/     useAutoScroll / useSmoothText / useSpeechInput…
    theme/     主题切换
    api.ts     HTTP + SSE 消费
```

## 数据目录

默认 `%APPDATA%/CareerCoach`（Windows）或 `~/.config/CareerCoach`，可用 `CORTEX_DATA_DIR` 覆盖：

```text
data/               app.db + checkpoints.db（LangGraph）
knowledge/          资料 + ChromaDB 索引
uploads/            附件
vault/              Obsidian 导出库（含 git 基线）
exports/            备份 zip / CSV / PDF
```
