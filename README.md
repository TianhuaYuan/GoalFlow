# 🧠 Cortex

**本地优先、可私有 Web 部署的自适应 AI 面试与学习教练**——把简历、JD、面试回答、测验、复习与讲解沉淀为可追溯证据，并持续生成下一步训练行动

[![Python](https://img.shields.io/badge/python-3.12+-blue)](https://python.org)
[![React](https://img.shields.io/badge/react-19-61dafb)](https://react.dev)
[![FastAPI](https://img.shields.io/badge/fastapi-0.115+-009688)](https://fastapi.tiangolo.com)
[![LangGraph](https://img.shields.io/badge/langgraph-1.2+-ea580c)](https://langchain-ai.github.io/langgraph)
[![License: MIT](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE)

> 你下载即用，数据全在本地，LLM key 你自己的。核心差异化：**Evidence-driven Capability Runtime + 自适应面试闭环**，不是又一个把多个 Worker 拼在一起的 Agent Demo。

## 秋招项目定位

Cortex 与另外两个项目的能力边界明确：

- `ai-resume-analyzer`：Agentic RAG、MCP、检索优化和求职内容全栈产品。
- `cr-agent`：request-scoped Supervisor-Worker、并行审查、容错和 Judge 评测。
- Cortex：长期学习状态、证据账本、确定性策略、用户确认干预和可恢复 Capability Job。

核心链路：

```text
Resume/JD → Capability Profile → Mock Interview → Evidence
         → Adaptive Follow-up → Intervention → Task/Review
         → New Evidence → Updated Learning State
```

详细边界见 [docs/adr/001-product-boundary.md](docs/adr/001-product-boundary.md)，架构取舍见 [docs/adr/002-evidence-driven-runtime.md](docs/adr/002-evidence-driven-runtime.md)，演示流程见 [docs/DEMO_SCRIPT.md](docs/DEMO_SCRIPT.md)。

---

## 🎯 为什么做 Cortex

市面上的学习工具要么是单向喂资料（学完就忘），要么数据锁云端（换个平台一切归零）。Cortex 走第三条路：

1. **数据主权**——全部数据在本地 `%APPDATA%/CareerCoach/`，可一键导出/备份/Obsidian 库迁移，你的数据永远属于你
2. **认知模式 MRI**——不是追踪"知识点掌握度"，而是跨主题聚类系统性错误（"你总忽略边界条件"），找的是真正的盲区
3. **学习飞轮闭环**——数据积累 → 盲区识别 → 专项训练 → 迁移探针复测 → 画像更新 → 自我进化，完整闭环，合成品空白

---

## ✨ 功能全景

| 模块 | 功能 |
|---|---|
| **🎯 目标管理** | 自然语言创建、多目标切换、验收标准、目标校准（基于进度自动建议调整） |
| **🗺️ 学习路线** | 方向调研、路线生成、每日任务、资源推荐（联网搜索）、人类在环审批 |
| **🧠 认知 MRI** | 跨概念聚类系统性错误（7 类缺口标签），盲区画像，专项训练 + 迁移探针复测 |
| **💬 费曼讲回去** | 语音 V2（Web Speech API），证据化评估（LLM 评分 + 引用校验），迁移门控 |
| **📝 自测复习** | AI 生成题库、LLM-as-Judge 判卷、FSRS 遗忘曲线、掌握度雷达、错题本 |
| **📚 知识库** | AI 生成（联网搜索 + 溯源引用）+ 用户导入（PDF/Obsidian）→ 向量索引 → 知识覆盖识别 |
| **🤖 Capability Agent** | 事件驱动学习闭环；能力模块只能提交提案，状态和干预由确定性模块控制 |
| **📈 洞察** | 能力图谱（React Flow）、认知盲区报告、统计趋势、学习轨迹 |
| **🔄 自我进化** | Reflexion 三阶段（反思→自我批判→自我修正），策略版本化 + 回滚 |
| **📦 Obsidian 导出** | MOC + 双链 + frontmatter + 三区分离（raw/curated/notes）+ git diff 审批 |
| **⚡ Token 透明** | 每次 LLM 调用记录 token，按功能/模型打标签，用量面板 + context-ring 圆环 |
| **🎤 语音输入** | Web Speech API（Chrome/Edge），费曼讲回去 + 对话框双入口 |

---

## 🌐 Web V1 与核心架构

Web V1 是单用户私有部署：Nginx 只暴露一个 Web 端口，FastAPI、SQLite、上传文件和向量索引不直接暴露公网。必须放在内网、Tailscale、Cloudflare Access 或已有身份网关之后。

```text
Learning action → LearningEvent → Evidence ledger → LearningState
               → StudyPolicy → Intervention proposal → user approval
```

事件和证据是长期学习状态的事实来源；LLM/Agent 只负责研究、解释、规划等能力提案。详细边界见 [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)。

## 🏗️ 兼容执行层架构

```
┌─────────────────────────────────────────────────────┐
│                    React 19 + TS + Vite              │
│  ┌──────────┐  ┌──────────┐  ┌────────────────────┐ │
│  │ Dashboard │  │AgentStudio│  │ 三栏学习工作台     │ │
│  │ Tasks     │  │ (SSE流式) │  │ (右panel可折叠)    │ │
│  │ Quiz      │  │ Plan Gate │  │ Markdown渲染      │ │
│  │ Feynman   │  │ Worklog   │  │ rAF打字机/吸底    │ │
│  │ Materials │  │ ToolCard  │  │ 工具/审批/用量卡片│ │
│  └──────────┘  └──────────┘  └────────────────────┘ │
│  ChatBox（浮动对话框 + 语音 + Markdown + 自动吸底）  │
└─────────────────────────────────────────────────────┘
                          │ SSE
┌─────────────────────────────────────────────────────┐
│              FastAPI + LangGraph 1.2                 │
│  ┌─────────────────────────────────────────────┐   │
│  │        Agent Supervisor（意图路由）          │   │
│  │  plan_generate │ mri │ weekly_report │ export │   │
│  └────┬──────────┬──────────┬──────────┬────────┘   │
│       │          │          │          │             │
│  ┌────▼────┐ ┌───▼───┐ ┌───▼───┐ ┌────▼────┐      │
│  │Planner  │ │Pattern│ │Stats  │ │Vault    │      │
│  │Researcher│ │Miner  │ │MetaCo │ │         │      │
│  │         │ │       │ │Mastery│ │         │      │
│  └─────────┘ └───────┘ └───────┘ └─────────┘      │
│  PlanGate（interrupt + 人类审批）                    │
│  AsyncSqliteSaver（checkpoint + 断点续跑）           │
└─────────────────────────────────────────────────────┘
                          │
┌─────────────────────────────────────────────────────┐
│         SQLAlchemy async + SQLite (WAL)              │
│    ChromaDB（向量检索）  │  FSRS（复习调度）         │
│    BKTUpdate（贝叶斯掌握度） │  Feynman-Loop（证据校验）│
└─────────────────────────────────────────────────────┘
                          │
                 ┌────────▼────────┐
                 │  本地数据目录    │
                 │ %APPDATA%/      │
                 │   CareerCoach/  │
                 │ config/ data/   │
                 │ knowledge/      │
                 │ vault/ exports/ │
                 └─────────────────┘
```

### 确定性内核 + LLM 外壳

调度/门控/掌握度/FSRS 走确定性代码，LLM 只做内容生成与评估。不是所有环节都用 Agent——确定性代码更快更可靠，LLM 只在需要创造力的地方介入。

### Capability Agent 架构

现有 LangGraph 作为高延迟能力的兼容执行层保留，Worker 被映射为 `resource_research`、`curriculum_proposal`、`assessment_interpretation` 等 Capability。它们接收受限快照，不拥有数据库写权限；用户确认后才允许执行提案。

---

## 🚀 快速开始

### 前置条件

- Python 3.12+
- Node.js 18+
- [uv](https://docs.astral.sh/uv/)（Python 包管理）

### 安装与运行

```bash
# 克隆仓库
git clone https://github.com/your-username/cortex.git
cd cortex

# 后端开发模式
cd backend
uv sync
uv run uvicorn main:app --host 127.0.0.1 --port 8087

# 前端（新终端）
cd frontend
npm install
npm run dev
```

浏览器打开 `http://localhost:5175`。私有 Web 模式见 [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md)。

### 演示数据

```powershell
backend/.venv/Scripts/python.exe backend/scripts/seed_demo.py seed
backend/.venv/Scripts/python.exe backend/scripts/seed_demo.py clear
```

清理命令只删除带 `[demo:cortex-v1]` 标识的数据，不会删除真实学习记录。

### 首次使用

1. 打开 Settings，配置 LLM Provider（填 API key + 选模型）
2. 完成 Onboarding（填目标，如"半年入门 AI Agent 开发"）
3. 后台自动生成学习计划 → 去 AgentStudio 审批
4. 开始学习：路线 → 自测 → 费曼讲回去 → MRI 盲区识别

---

## 🧪 测试

```bash
cd backend
uv run pytest                    # 全量
PYTHONIOENCODING=utf-8 uv run pytest -q  # Windows 静默模式
```

前端：

```bash
cd frontend
npm run build                    # 严格 TS 编译 + 生产构建
```

---

## 📊 技术栈

| 层级 | 技术 |
|---|---|
| **后端** | FastAPI · SQLAlchemy 2.0 async · SQLite (WAL) · LangGraph 1.2 · ChromaDB |
| **前端** | React 19 · TypeScript · Vite 6 · recharts · React Flow |
| **AI** | LLM（OpenAI 兼容 API，支持 DeepSeek/OpenAI/通义/Ollama）· FSRS 复习调度 · BKTUpdate 贝叶斯掌握度 · Feynman-Loop 证据校验 |
| **学习算法** | 认知模式 MRI（跨概念聚类）· 学习飞轮闭环 · Reflexion 三阶段自我进化 · 迁移探针复测 |
| **Agent** | Event-driven Blackboard · Capability proposal · deterministic policy · LangGraph compatibility adapter · SSE/checkpoint |
| **前端 UI** | Markdown 渲染（react-markdown + GFM）· rAF 打字机 · 自动吸底 · 工具调用卡片 · 审批卡内嵌对话流 · token 圆环 |
| **导出** | Obsidian 库（MOC + 双链 + 三区分离）· PDF（fpdf2）· CSV · zip 备份 |

---

## 📁 项目结构

```
cortex/
├── backend/
│   ├── core/           # 配置、数据库、异常、重试
│   ├── models/         # SQLAlchemy 模型（target/skill/quiz/blindspot/policy/agent…）
│   ├── schemas/        # Pydantic 请求/响应 schema
│   ├── routers/        # API 端点（targets/materials/quiz/agent/export…）
│   ├── services/       # 业务逻辑核心
│   │   ├── agent/      # 多 Agent 编排（Supervisor/Workers/PlanGate/Runner）
│   │   ├── llm/        # LLM 统一抽象（AsyncOpenAI + retry + breaker）
│   │   ├── mri.py      # 认知模式 MRI
│   │   ├── meta_coach.py   # Reflexion 自我进化
│   │   ├── fsrs_service.py # FSRS 复习调度
│   │   └── adaptive.py     # 自适应闭环
│   └── tests/          # 187 用例 / 38 文件
├── frontend/
│   └── src/
│       ├── pages/      # 页面（Dashboard/AgentStudio/Roadmap/Quiz/Feynman…）
│       ├── components/ # 组件（ChatBox/MarkdownText/ToolCallCard/ApprovalCard…）
│       ├── hooks/      # hooks（useSmoothText/useAutoScroll/useSpeechInput…）
│       └── api.ts      # SSE 流式消费
├── vendor/             # 23 个参考项目（deep-dive 索引见 docs/）
└── docs/               # vendor-deep-dive.md + 架构文档
```

---

## 🎯 核心差异化

| 特性 | Cortex | 传统学习软件 | 云端工作台 |
|---|---|---|---|
| 数据主权 | ✅ 100% 本地 | ❌ 锁平台 | ⚠️ 可导出 |
| 认知 MRI | ✅ 跨概念盲区聚类 | ❌ | ❌ |
| 学习飞轮 | ✅ 闭环自进化 | ⚠️ 单向 | ⚠️ 单向 |
| BYOK | ✅ 自己的 key | ❌ | ⚠️ 平台 key |
| 离线可用 | ✅（Ollama） | ❌ | ❌ |

---

## 📄 License

MIT License - 详见 [LICENSE](LICENSE)

---

## 🙏 致谢

本项目的实现大量借鉴了以下开源项目的成熟设计（完整索引见 [docs/vendor-deep-dive.md](docs/vendor-deep-dive.md)）：

- **py-fsrs** — FSRS 复习调度算法
- **tutor-mcp** — BKTUpdate 贝叶斯掌握度 + 选择管线
- **Feynman-Loop** — 证据校验 + 迁移门控
- **cr-agent** — BaseWorker 模板方法 + Supervisor 图
- **agent-ui** / **assistant-ui** / **CopilotKit** / **hermes-webui** / **lobe-chat** — Agent 前端 UI 套件
- **obsidian-knowledge-agent** — Obsidian 三区分离 + git diff 审批

---

<p align="center">
  <i>Built with ❤️ for learners who own their data.</i>
</p>
