> **状态：已归档（2026-08-13）**。本文为历史决策/过程文档，保留供演进上下文参考；当前实现以 `docs/ARCHITECTURE.md` 与最新源码为准。

# Cortex 成熟产品参考研究（2026-08-11）

本文件只记录可用于 Cortex 最终收尾的产品与工程模式。外部资料均视为参考，不把第三方产品的页面、品牌或架构原样搬入 Cortex。

## 1. Open WebUI

官方仓库：https://github.com/open-webui/open-webui

可借鉴：

- Chat-first 工作区、会话历史、模型与知识附件选择。
- 本地优先与私有部署并存，SQLite/PostgreSQL 和本地/对象存储可切换。
- Provider、Knowledge、Memory、Usage Analytics、RBAC、PWA、OpenTelemetry 的完整产品边界。
- 长任务的实时工作流展示、消息排队和失败后恢复提示。

边界：

- Open WebUI 当前许可证包含品牌保留要求，不能把其前端直接复制后移除品牌。
- Cortex 只借鉴信息架构、交互模式和部署经验；组件应自行实现或使用 MIT/Apache 依赖。

## 2. AnythingLLM

官方仓库：https://github.com/Mintplex-Labs/anything-llm

可借鉴：

- Workspace 作为对话、文档、Agent 配置和权限的统一归属边界。
- 文档采集与聊天运行时拆分，上传、解析、索引状态可单独观察。
- Local-first、BYOK、桌面与 Docker 部署并存。
- 多用户模式不改变核心工作区交互模型。

适用于 Cortex：把 `Workspace` 定义为学习数据的归属边界；Materials 采用可恢复 ingestion job；桌面模式自动进入本地 workspace，Web 模式走身份认证。

## 3. LibreChat

官方仓库：https://github.com/danny-avila/LibreChat

可借鉴：

- 会话搜索、编辑/重提/继续、附件与多 Provider 配置。
- resumable streams：网络中断后从持久化事件恢复，而不是把浏览器连接当任务状态。
- OAuth2/LDAP/Email 登录、多用户权限和管理边界。
- Agent、MCP、工具调用和普通聊天使用统一消息时间线。

适用于 Cortex：聊天与 Capability 运行使用统一事件协议；SSE 只投影持久化 `JobEvent`；Agent 运行记录作为调试视图，而不是普通用户的核心入口。

## 4. Langfuse

官方仓库：https://github.com/langfuse/langfuse

官方文档：https://langfuse.com/docs

可借鉴：

- trace/session/observation 层级，覆盖 LLM、retrieval 和 agent action。
- Dataset、dataset run、人工标注、代码 evaluator、LLM-as-a-Judge 组合评测。
- Prompt 版本、模型版本、成本和 latency 与一次运行关联。

适用于 Cortex：内部保留轻量 `request_id/job_id/event_id/capability_version`；可选接入 Langfuse，不让外部平台成为运行必需依赖。领域评测重点是证据覆盖、追问相关性、干预质量和状态一致性。

## 5. 采用原则

| 参考来源 | 借鉴内容 | Cortex 自有实现 |
|---|---|---|
| Open WebUI | Chat-first shell、Provider/Knowledge 设置、状态反馈 | 学习闭环、面试工作台、Evidence 页面 |
| AnythingLLM | Workspace、文档采集生命周期、本地/服务器双模式 | Learning Workspace、EvidenceLedger、LearningState |
| LibreChat | 可恢复流、多用户会话边界、工具时间线 | JobEvent SSE、Capability invocation、学习任务联动 |
| Langfuse | trace/dataset/evaluation 组织方式 | 面试评测集、事件 replay、干预与学习效果指标 |

## 6. 最终技术决策

- 不整体迁移到任何参考项目，避免 Cortex 变成换皮 fork。
- 不复制 Open WebUI 前端源码。
- 可复用 MIT/Apache 依赖和通用组件，但保留 LICENSE/NOTICE 与来源记录。
- 运行时默认采用数据库持久化 Job + Outbox；不为简历展示强行引入 Redis/RabbitMQ。
- 支持 `desktop` 与 `web_private` 两种正式模式，不把公开 SaaS 当本轮收尾目标。
