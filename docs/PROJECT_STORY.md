# Cortex 项目故事

Cortex 不是“多放几个 Agent”的聊天 Demo，而是一个面向长期学习和面试准备的 adaptive coaching runtime。

## 问题

用户真正缺少的不是一次回答，而是能持续记录“做过什么、答得怎样、证据是否充分、下一步为什么这样安排”的系统。

## 核心取舍

- 用 `LearningEvent + LearningEvidence` 保存事实，用 `LearningStateSnapshot` 提供快速读取。
- Policy 只生成 proposal；涉及任务创建等副作用必须经过用户确认。
- LangGraph/Worker 是 Capability adapter，不是业务真相源；Job、JobEvent、Outbox 和数据库状态负责恢复。
- Desktop 使用 SQLite + local-first；web_private 通过 workspace、身份和可替换存储支撑服务化。

## 与另外两个项目的边界

`ai-resume-analyzer` 展示 Agentic RAG/MCP 的资料分析产品化；`cr-agent` 展示 Supervisor-Worker 编排和可靠执行；Cortex 展示长期状态、证据驱动策略、用户确认和 replay/evaluation。

## 可演示证据

一次自测或模拟面试会产生 event/evidence/state/proposal；用户确认后才创建任务；断开 SSE 后可以按 cursor 补发；worker 重启后 stale job 进入 recoverable；导出可以带走自己的资料和状态。
