# Cortex

本地优先的自适应 AI 学习与面试教练：把测验、面试、复习沉淀为可追溯证据，识别跨概念认知盲区，生成下一步训练行动。

## 设计思路

市面上的学习工具要么单向喂资料（学完就忘），要么数据锁云端（换平台就归零）。Cortex 走第三条路：

1. **数据主权**——所有数据在本地（`%APPDATA%/CareerCoach/`），可导出 Obsidian 库 / 备份 zip。
2. **确定性内核 + LLM 外壳**——掌握度、调度、门控由确定性代码算；LLM 只产出内容与提案，不直接改状态。无 LLM 时全功能降级可用。
3. **证据驱动**——每次学习动作产生事件 → 证据账本 → 状态投影 → 策略 → 干预提案 → 用户确认 → 任务。

## 功能

| 模块 | 说明 |
|---|---|
| 目标与路线 | 目标 → 调研 → 计划生成（人类在环审批）→ 每日任务，含目标校准 |
| 自测与复习 | AI 出题、证据化判卷（引用校验防放水）、BKT 掌握度、FSRS 复习调度 |
| 认知盲区 | 错误作答聚类（费曼 7 类缺口），跨概念识别系统性盲区，迁移探针复测 |
| 费曼讲回去 | 语音输入，证据化评估，防回音复习调度 |
| 知识库 | 生成 / 导入 / 向量检索（ChromaDB 本地 ONNX），覆盖度识别 |
| 能力图谱 | 从学习计划播种主题，React Flow 可视化掌握度与依赖 |
| 模拟面试 | 自适应追问，回答留痕进证据账本 |
| 自动化 | 多 Agent 编排（计划/诊断/周报/导出），SSE 实时进度，人类审批 |
| 导出 | Obsidian 库（git diff 审批）、CSV/PDF 报告、全量备份 |

## 架构

```mermaid
flowchart LR
    subgraph Frontend[React 19 工作台]
        Chat[Chat SSE 对话]
        Studio[AgentStudio 自动化]
        Pages[14 个功能页]
        Workbench[右侧学习工作台]
    end

    subgraph Backend[FastAPI + SQLite]
        LLM[统一 LLM 抽象<br/>retry + 熔断]
        Agent[Agent 编排<br/>LangGraph 4 intent / 7 worker]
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

```mermaid
flowchart LR
    subgraph 学习闭环
        A[学习动作] --> B[LearningEvent]
        B --> C[Evidence 账本]
        C --> D[State 投影]
        D --> E[策略引擎]
        E --> F[干预提案]
        F --> G{用户确认}
        G -->|批准| H[任务 / 复习]
        H --> A
    end
```

### 分层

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

浏览器打开 `http://localhost:5175`。

### 演示数据

```bash
cd backend
uv run python -m scripts.seed_demo seed   # 播种
uv run python -m scripts.seed_demo clear  # 清理（只删带 [demo] 标识的数据）
```

### 首次使用

1. Settings 配置 LLM Provider（填 key + 选模型，支持 DeepSeek/OpenAI/Qwen/Ollama）。
2. Onboarding 填目标（如"半年入门 AI Agent 开发"）。
3. 后台自动生成计划 → AgentStudio 审批。
4. 开始学习：路线 → 自测 → 费曼 → MRI。

## 测试

```bash
cd backend
uv run pytest                    # 177 用例
PYTHONIOENCODING=utf-8 uv run pytest -q   # Windows 下中文输出乱码时加前缀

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
vendor/      本地复用参考（第三方项目）
```

## 数据目录

默认 `%APPDATA%/CareerCoach/`（Windows）或 `~/.config/CareerCoach`，可用 `CORTEX_DATA_DIR` 覆盖：

```text
data/               app.db + checkpoints.db（LangGraph）
knowledge/          资料 + ChromaDB 索引
uploads/            附件
vault/              Obsidian 导出库（含 git 基线）
exports/            备份 zip / CSV / PDF
```
