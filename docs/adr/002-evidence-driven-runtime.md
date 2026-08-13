> **状态：已归档（2026-08-13）**。本文为历史决策/过程文档，保留供演进上下文参考；当前实现以 `docs/ARCHITECTURE.md` 与最新源码为准。

# ADR-002：Evidence-driven Capability Runtime

- Status: accepted
- Date: 2026-08-11

## Decision

产品主控制链路采用：

```text
Command
→ Domain Runtime
→ LearningEvent + Evidence + Outbox
→ State Projector
→ PolicyEngine
→ InterventionProposal
→ User Decision
→ Task/Review/Capability Job
→ New Evidence
```

LangGraph 只作为高延迟 Capability 的执行适配器。它不能直接决定或写入 Task、Review、Mastery、Policy 等业务状态。

## Invariants

1. 事件具有 `event_id`、`schema_version`、`correlation_id`、`causation_id` 和 `idempotency_key`。
2. 同一个幂等键最多产生一次领域副作用。
3. Capability 只接受结构化 request 和只读 snapshot，返回结构化 `CapabilityResult`。
4. Agent/LLM 输出必须通过 schema、confidence 和 provenance 校验。
5. SSE 是 JobEvent 的投影，不是任务状态来源。
6. Mastery、Blindspot 和 Progress 可以由事件 replay 重建。

## Rejected alternatives

- 不继续扩展全局 Supervisor；它与 `cr-agent` 的核心能力重复。
- 不把所有业务状态塞进 LangGraph checkpoint；checkpoint 只保存执行上下文。
- 不以 Redis/RabbitMQ/Kubernetes 作为本轮前置条件；单数据库 Outbox 足够支撑私有 Web 产品。
