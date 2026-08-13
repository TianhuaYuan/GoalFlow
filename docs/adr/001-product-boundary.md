> **状态：已归档（2026-08-13）**。本文为历史决策/过程文档，保留供演进上下文参考；当前实现以 `docs/ARCHITECTURE.md` 与最新源码为准。

# ADR-001：Cortex 产品边界与三项目分工

- Status: accepted
- Date: 2026-08-11

## Decision

Cortex 定位为“本地优先的自适应 AI 面试与学习教练”。主用户链路为：

```text
简历/JD → 能力画像 → 模拟面试 → 证据 → 自适应追问 → 训练任务 → 状态更新
```

现有 Chat、Roadmap、Quiz、Revision、Feynman、Materials、Skill Graph、Insights、Export、Settings 和 Agent Studio 功能全部保留；只调整信息架构和投入优先级。

## Project boundary

| Project | Main problem | Architecture story |
|---|---|---|
| ai-resume-analyzer | 生成和优化求职内容 | Agentic RAG、MCP、检索与全栈产品 |
| cr-agent | 分析一次代码变更 | request-scoped Supervisor-Worker、容错、Judge 评测 |
| Cortex | 根据长期学习证据决定下一步 | Event/Evidence/State/Policy、Capability Runtime、replay |

Cortex 的普通用户界面不得以“多个 Agent 协同”作为价值主语；Agent Studio 降级为 Automation Runs 调试视图。

## Deployment boundary

- `desktop`：SQLite、本地文件、ChromaDB、自动创建 Local Owner，仅允许 loopback。
- `web_private`：认证、Workspace 隔离、PostgreSQL 推荐、私有网络或 Access 网关。
- 本轮不做公开 SaaS、计费和开放注册，但数据模型从第一天保留 User/Workspace/Membership 边界。

## Consequences

- 用户价值由学习闭环定义，不由 Agent 数量定义。
- 允许继续复用现有 Worker，但必须通过 Capability contract。
- 所有新增功能必须产生或消费 LearningEvent/Evidence，否则只能作为展示层辅助功能。
