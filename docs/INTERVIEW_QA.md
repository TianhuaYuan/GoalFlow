# Cortex 面试问答提纲

> 重写于 2026-08-13，答案基于最新源码。面向「设计/架构」类追问，先讲结论再讲机制。

---

## Q1. 为什么不用一个全局 Supervisor 管所有事？

**结论**：Cortex 的真相源是**事件/证据账本**，不是 Agent 编排。Supervisor 擅长编排，不适合做业务状态源。

**机制**：
- 学习动作 → `LearningEvent`（21 种受控类型，带 idempotency/correlation/causation）→ `LearningEvidence` 账本 → `projector` 投影 `LearningStateSnapshot` → `policy.py` 确定性策略 → `InterventionProposal` → 用户确认 → 任务。
- LangGraph 只处理 4 种高延迟 intent（plan_generate/mri/weekly_report/obsidian_export），作为 **Capability 执行适配器**。
- 状态可从证据 **replay 重建**，重放一致率是评测指标。

**面试话术**：编排层管「怎么做」，事件账本管「发生了什么」。把决策放进可审计、可重放的账本，比塞进 Agent 状态机更可靠。

---

## Q2. 事件（Event）和 CRUD 的关系？

**结论**：CRUD 管当前工作界面，事件管**可审计事实**，状态快照提升读性能。

**机制**：
- 领域表（targets/tasks/quiz_attempts）是业务写入面。
- `LearningEvent` 记录发生了什么（事件溯源），`LearningEvidence` 记录证据（含 provenance），`LearningStateSnapshot` 是投影后的读模型（版本递增，`projected_from_event_id` 标记来源）。
- 干预写入任务时，事件 + Outbox 消息**同事务提交**，保证「状态写入与消息投递」原子一致。

---

## Q3. Outbox 与幂等怎么做的？

**结论**：Outbox 保证「本地状态写入」与「待投递消息」同事务；幂等键防重试/重复投递/SSE 重连重复副作用。

**机制**：
- `enqueue_outbox`：OutboxMessage 与业务写入同一事务（pending → claimed → processed/retry 延迟 30s）。
- 幂等三处：
  1. `create_and_publish` 按 `idempotency_key` 查重，重复事件直接返回已存在。
  2. Agent `AgentEvent` 带 `idempotency_key` + 唯一 `event_id`。
  3. `AgentActionExecution` 表对 `idempotency_key` 唯一约束，`claim_action/complete_action` 防副作用双执行。
  4. AgentRun 状态迁移 `transition_run_status` 原子 UPDATE，防 approve/resume 并发。

---

## Q4. 为什么桌面端用 SQLite？

**结论**：local-first 约束下，SQLite 易安装、易备份、零运维；已抽象 workspace/身份/DB 边界为 web_private 迁移留路。

**机制**：
- `core/database.py`：`sqlite+aiosqlite` + `PRAGMA journal_mode=WAL` + `foreign_keys=ON`（写 QPS>200 / 库>10GB / 多副本 / 行级权限是迁移 PostgreSQL 的信号）。
- LangGraph checkpoint 独立 `checkpoints.db`（AsyncSqliteSaver 自管表，与 app.db 隔离）。
- `web_private` 用 asyncpg + JWT + WorkspaceScopedMixin 强制隔离，同一套模型两套引擎。

---

## Q5. 自适应策略怎么避免「AI 越权」？

**结论**：策略只出**提案**，用户确认后才 action；决策留痕（decision reason + 事件）。

**机制**：
- `propose_intervention`（policy.py）是纯规则：连续 3 次错误且信心≥0.75 → `transfer_probe`（`requires_user_confirmation=True`）；到期复习 → `review`；否则 → `practice`。
- `decide_intervention_transaction`（learning/runtime.py）：draft→approved/rejected/deferred/undone，approved 才幂等创建任务，写入 `decision_reason` + `intervention.confirmed` 事件。
- PlanGate 同理：`interrupt` 打断 → 审批 → `_apply_decision` 仅 draft→active。

---

## Q6. 怎么证明不是 Demo？

**结论**：展示错误、重试、恢复、权限、幂等、证据回放和评测，而非只展示正常路径。

**可演示的证据**：
1. **容错**：LLM 熔断（5 次失败 OPEN 30s）、重试（2 次 base 1s）、Worker 超时降级、stale job 恢复。
2. **幂等**：重复事件/重复请求返回已存在；SSE 重连按 event_id 补齐。
3. **审计**：AgentEvent / CapabilityJobEvent / LearningEvidence 全链路留痕。
4. **回放**：`replay_learning_events.py` 产生稳定 hash，重放一致率可断言。
5. **降级**：无 LLM 时全功能可用（模板计划/规则判卷/MRI fallback）——证明不是「必须有 LLM 才能跑」。

---

## 附加高频追问速答

| 问题 | 一句话答案 |
|---|---|
| LangGraph 为什么？ | StateGraph + reducer + checkpointer + interrupt 一等公民；静态装配避免动态路由不可控 |
| 死循环怎么防？ | recursion_limit + intent 静态装配（无动态循环）+ Worker 超时 + 熔断 + Reflexion 限 2 轮 |
| 判卷怎么防幻觉？ | LLM 只出得分点+引用，代码算分；`verify_quotes` SequenceMatcher≥90% 校验，引用不到降级 0 分 |
| 无 LLM 怎么判卷？ | 选择题 scry 归一化 + levenshtein 近误；简答题中性待人工 |
| SSRF 怎么防？ | `url_policy.py`：web_private 拒绝 private/loopback/link-local/reserved/metadata URL |
| 密码怎么存？ | Argon2id；refresh token 只存 SHA-256 hash |
| 对话无限膨胀怎么办？ | 15/15/70 预算 + cannonball 中部截断 + 原子 turn 切分（不拆散 tool_calls 对） |
| BKT 和线性步进区别？ | 贝叶斯后验同时考虑 slip/guess/learn/forget 四参数，比线性加分更准；0.95 门控 mastered |
