# Cortex 架构

> 本文档基于 `backend/` 源码亲读重写（2026-08-13）。与旧版差异：以**实际代码结构**为准，废弃早前「五模块」的文档化命名，还原真实的分层与运行时。
> 技术栈现状：FastAPI + SQLAlchemy async + SQLite(WAL)/PostgreSQL + LangGraph 1.2.7 + ChromaDB(本地 ONNX) + React 19 + Vite 6 + Tailwind 4。

---

## 1. 产品定位

**Cortex —— 本地优先（local-first）的自适应 AI 学习与面试教练。**

面向学习者：沉淀简历/JD/面试/测验为**可追溯证据**，跨概念识别**系统性认知盲区**，生成下一步训练行动。核心差异化是「**确定性内核 + LLM 外壳**」：

- **数据主权**：所有数据默认存本地（`%APPDATA%/CareerCoach/`），一键导出 Obsidian 知识库，数据永远属于用户。
- **不是所有环节都用 Agent**：LLM 只产出提案与内容，**状态变更与干预由确定性策略内核控制**——更快、更可靠、可审计。
- **证据驱动**：学习动作 → 事件 → 证据账本 → 状态投影 → 策略 → 干预 → 任务 → 新证据，形成闭环。

---

## 2. 总体分层

```
frontend/  React 19 工作台（Chat-first + AgentStudio 自动化控制台）
    │  HTTP/JSON + SSE 双协议
backend/
    ├─ main.py            FastAPI 入口：27 个 router、lifespan、静态托管
    ├─ core/              基础设施（配置/DB/安全/熔断/重试/中间件/工作区）
    ├─ models/            43 张表（SQLAlchemy async）
    ├─ routers/           27 个 API 路由
    ├─ services/          业务层（LLM/Agent/学习闭环/能力运行时/算法）
    ├─ schemas/           Pydantic 契约
    ├─ alembic/           版本化迁移
    ├─ scripts/           冒烟/评测/故障注入/重放/演示数据
    └─ tests/             187 用例 / 38 文件
deploy/nginx/             web_private 反代
vendor/                   18 个可复用开源项目索引（见 docs/vendor-deep-dive.md）
```

---

## 3. 核心：自建 Agent 可靠执行运行时（DB 即事实源）

这是本项目工程上最硬的部分，位于 `services/agent/runner.py` + `routers/agent.py`。不依赖 LangGraph 自带流式，而是**自己消费 astream 事件落库**：

```
POST /api/agent/run  →  创建 AgentRun（status=running，thread_id 带 uuid 防并发串扰）
                        后台 asyncio.Task 执行：
  _run_graph:
    _claim_run（lease 竞态）→ make_checkpointer → build_agent_graph
    → astream(stream_mode=["updates","tasks","custom"])
    → _consume_stream 逐事件写 AgentEvent（DB 即事实源）
    → snapshot 判终态：next 非空 → awaiting_approval（写 interrupt 事件）
                      next 空   → done（写 usage 事件 + record_usage）
GET  /api/agent/stream/{run_id}?after=<event_id>
    SSE 增量回放 + tail 轮询（300ms）+ 15s keepalive
    → 断连重连按 event_id 补齐、跨重启可回放
POST /api/agent/runs/{id}/approve   resume（interrupt → 幂等 apply）
POST /api/agent/runs/{id}/cancel    取消运行中任务 / 直接置 cancelled
```

**关键可靠性机制：**

| 机制 | 实现 | 源码 |
|---|---|---|
| **lease 竞态** | `_claim_run` 原子 UPDATE（status + lease_until < now），`_heartbeat` 续约 60s | runner.py |
| **stale 恢复** | 启动时 `recover_stale_runs()` 把过期 running 置 recoverable，可安全 resume | runner.py / main.py |
| **事件幂等** | AgentEvent 带 `idempotency_key`、`event_id`、`parent_event_id`、`cause_by`、schema_version | models/agent.py |
| **SSE 增量回放** | stream 端点 `?after=` 补齐，尾轮询，断连重连不丢事件 | routers/agent.py |
| **审批幂等** | `transition_run_status` 原子状态迁移防 approve/resume 双执行；plan_gate `_apply_decision` 仅 draft→active | runner.py / plan_gate.py |
| **token 审计** | usage 事件 + `record_usage`（feature=Agent:{intent}），`_meta` 写入 state_snapshot | runner.py |

---

## 4. LangGraph 多 Agent 编排（受约束执行适配器）

`services/agent/` 将 LangGraph 定位为**高延迟能力的执行适配器**，真相源仍是事件/证据账本。

**4.1 静态装配（graph.py）**：4 种 intent 决定 worker 集合，编译期确定（无动态 decompose）：

| intent | workers | 流程 | gate |
|---|---|---|---|
| `plan_generate` | researcher, planner | START→research→quality_gate(可重试)→planner→aggregate→plan_judge→**plan_gate(人类审批)**→END | ✅ |
| `mri` | pattern_miner | START→pattern_miner→aggregate→evidence_judge→END | — |
| `weekly_report` | stats, meta_coach, pattern_miner, mastery_judge | 四 worker 并行 fan-out→aggregate→consistency_judge→END | — |
| `obsidian_export` | vault | START→vault→aggregate→END | — |

**4.2 受约束工作流（workflow.py）**：`WorkflowSpec` 声明式声明 entrypoint/transitions/limits，`ConstrainedSupervisor.choose` 只允许声明过的迁移——图状态机非法迁移在装配期即抛错（如 plan_generate 缺 researcher→planner 迁移直接 ValueError）。

**4.3 Worker（Template Method）**：`BaseWorker` 抽象基类，`__init_subclass__` 编译时校验 role/system_prompt 非空；`run()` 具体模板（open session → `_execute` 带超时 → 永不抛），子类只实现 `_execute`。容错四层：
1. `_execute` 超时（`asyncio.wait_for`，默认 `settings.llm_timeout_seconds`）→ 降级
2. `_execute` 抛异常 → 降级（不阻塞整条链路，Partial Failure）
3. `_call_llm` 走 LLMClient（with_retry + CircuitBreaker），流式优先推 token
4. `_parse_response` 解析失败 → 降级标记

**4.4 声明式 Action 契约（actions.py）**：Worker 不直接写领域表，调用 `Action`（stateless，运行时注入 db/llm_client），带 `side_effect` 标记与 `idempotency_key(run_id, params)` 构造。幂等执行见 `idempotency.py`（claim_action/complete_action）。

**4.5 质量评估（quality.py）**：`plan_generate` 的 PlanJudge + `research_quality_gate`（不合格重试）；`mri` 的 EvidenceJudge；`weekly_report` 的 ConsistencyJudge。

**4.6 人类在环（plan_gate.py）**：aggregate 后 `interrupt(payload)` 打断，图停 `awaiting_approval`；前端 ApprovalCard 内嵌对话流审批，resume 后 `_apply_decision` 幂等守卫防副作用双执行。

---

## 5. 事件驱动学习闭环（services/learning/）

**主循环：**

```
Learning action → LearningEvent → Evidence 账本 → State projector → Policy engine
→ InterventionProposal → 用户确认 → Task/Review → 新 Evidence
```

- **21 种受控事件**（`ALLOWED_EVENT_TYPES`）：assessment.*、chat.message、quiz.completed、interview.*、review.rated、feynman.evaluated、material.imported、task.*、focus.recorded、intervention.*、capability.completed。非法类型直接 `ValueError`。
- **事件总线（event_bus.py）**：in-process `EventBus`，`create_and_publish` 强制幂等键查重 + 自动落默认 Evidence + 触发 projector。事件带 `event_id/schema_version/correlation_id/causation_id/idempotency_key`。
- **证据账本（LearningEvidence）**：每类评估产出带 `provenance` 的证据记录，审计可回溯。
- **状态投影（projector.py）**：按 subject 聚合证据 → `LearningStateSnapshot`（mastery/uncertainty/error_streak/evidence_count），版本递增，`projected_from_event_id` 标记来源。
- **确定性策略引擎（policy.py）**：`propose_intervention` 纯规则——连续 3 次错误且信心≥0.75 → `transfer_probe`（需用户确认）；到期复习 → `review`；否则 → `practice`。
- **干预状态机（runtime.py）**：draft→approved/rejected/deferred/undone，approved 时幂等创建 `LearningTask`（`task:proposal:{id}` 键），事件 + Outbox 同事务提交。
- **Outbox（outbox.py）**：`enqueue_outbox` 与业务写入同事务，claim→processed/retry（延迟 30s），保证「状态写入与消息投递」原子一致。

---

## 6. Capability Job 运行时（services/capability/）

`CapabilityRegistry`（name 唯一注册）+ `CapabilityJob/CapabilityJobEvent/CapabilityInvocation` 三表：

- 幂等：`enqueue_job` 按 `idempotency_key` 查重
- 重试：`execute_job` 失败 → `recoverable`（attempt < max_attempts）否则 `failed`
- stale 恢复：`recover_stale_jobs`（启动时把超时 running 置 recoverable）
- 审计：每步追加 `CapabilityJobEvent`（queued/started/succeeded/failed/cancelled/recoverable），`CapabilityInvocation` 记录 input/output/latency/cost_tokens
- 取消/重试：`cancel_job`/`retry_job`（事件溯源式）

Capability-agent 契约（learning/capabilities.py）：Capability 只收结构化 request + 只读 snapshot，返回 `CapabilityResult`——不拿 SQLAlchemy session、不写领域表。

---

## 7. 确定性内核 + LLM 外壳（学习算法）

| 算法 | 定位 | 核心机制 | 源码 |
|---|---|---|---|
| **BKT** 贝叶斯知识追踪 | 掌握度更新 | 正确/错误两分支贝叶斯后验 + 遗忘转移 + clamp；0.95 门控 mastered、0.6 弱项、7 天 10% 时间衰减、弱项任务 importance+1、BKT 参数持久化到 skill_topics.p_* | services/bkt.py, adaptive.py |
| **FSRS** 遗忘曲线 | 复习调度 | py-fsrs 集成，4 级评分（Again/Hard/Good/Easy），时区一致处理，reschedule_card 历史重放迁移 | services/fsrs_service.py |
| **MRI** 认知盲区 | 系统性错误识别 | 收集 score<0.6 作答 → LLM 标 7 类缺口标签（无 LLM 确定性 fallback）→ 跨概念聚类（同缺口在 ≥2 主题出现 = 系统性）→ BlindspotProfile | services/mri.py |
| **Reflexion** 策略自我进化 | 教学策略演化 | 三阶段：反思草稿 → 自我批判 → 自我修正（≤2 轮）；三层学习者画像（protocols/stable_patterns/observations，证据阈值 2 条升级、无证据降级防编造）；无 LLM 走规则演化；参数钳制兜底 | services/meta_coach.py |
| **证据化判卷** | 判卷 | LLM 只产得分点+逐字引用，代码算分 Σscore/Σmax；`verify_quotes` 引用校验（SequenceMatcher≥90%）；无 LLM 规则判卷（scry 归一化 + levenshtein 近误） | services/quiz_grader.py |

---

## 8. 统一 LLM 抽象（services/llm/client.py）

- 所有 provider（DeepSeek/OpenAI/通义/Ollama）都是 OpenAI 兼容端点，**单 AsyncOpenAI client** 覆盖，仅 base_url/api_key/model 不同。
- `with_retry`（RetryBudget：2 次重试、base 1s）+ 每 provider 独立 `CircuitBreaker`（5 次失败 OPEN、30s 恢复、HALF_OPEN 单试探）。
- `usage_totals` 每 client 累计，供长时 Agent 运行暴露真实用量。
- provider 从 `providers` 表取 active；无 active 返回 None，调用方走确定性 fallback（全功能可用）。

---

## 9. 双部署模式与身份（core/ + models/identity.py）

| | desktop（默认） | web_private |
|---|---|---|
| 存储 | SQLite + WAL + 外键 | PostgreSQL 推荐（asyncpg） |
| 身份 | 无认证，启动自动创建 local owner + 默认 Workspace | Email/Password + Argon2id + HS256 JWT access(15min)/refresh(30d，只存 hash) |
| 认证 | ActorMiddleware 直接放行 | 白名单路径（health/auth/docs）外一律 401 |
| 安全头 | nosniff/DENY frame/same-origin referrer/Permissions-Policy | 追加 CSP `default-src 'self'` |
| Provider URL | 任意 http(s) | **SSRF 防护**（url_policy.py：拒绝 private/loopback/link-local/reserved/metadata） |
| 数据边界 | 默认 workspace_id=1 | User/Workspace/Membership 强制隔离，token 内 workspace_id 经 ActorContext 注入所有 ORM 读写 |

`CORTEX_APP_ENV=web_private` 时要求设置 `CORTEX_DATA_DIR` 与真实 `CORTEX_AUTH_SECRET`，否则启动即抛错。

---

## 10. 前端架构（React 19 工作台）

- **栈**：React 19 + Vite 6 + Tailwind 4 + Radix UI + @xyflow/react + recharts + lucide-react + framer-motion + react-markdown(GFM)。
- **状态**：无全局 store。页面级 useState + 一次性 `useEffect + api.get` 加载；跨页仅路由 + localStorage token。recharts 无法解析 CSS var()，用 `useCssVar('--chart-1')` 运行时读取主题令牌注入 SVG。
- **双 SSE 协议**（api.ts `consumeSSE`）：兼容 Agent 编排（`event: X\ndata: {json}`）与对话流（纯 `data:`），乱序兜底靠 epoch + seq。
- **ChatBox**：SSE 流式 + `<think>` 推理块折叠 + rAF 打字机平滑 + 自动吸底 + 附件（PDF/TXT/MD ≤10MB）+ Web Speech API 语音输入。
- **AgentStudio**：4 intent 选择 → 进度节点（pending/running/done）→ ToolCallCard 工具链（Worklog 按 parentId 递归）→ ApprovalCard 审批卡 → 运行历史；刷新后从 event log 重放恢复未结束 run。
- **14 个功能页**：Chat `/`、AgentStudio `/agent`、Dashboard、Roadmap、Tasks、Interview、Quiz、Revision、Feynman、Materials、SkillGraph、Insights、Export、Settings。
- **RightPanel**：右侧学习工作台（今日任务/目标进度/Token 用量/干预提案审批）——与 Agent 流内审批并列为第二条人机确认通道。

---

## 11. 关键数字

| 项 | 值 |
|---|---|
| 数据库表 | 43 张 |
| 学习事件类型 | 21 种 |
| Agent intent / Worker | 4 / 7 |
| 后端测试 | 187 用例 / 38 文件 |
| LLM 重试 / 熔断 | 2 次 base 1s / 5 次失败 30s 恢复 |
| Agent lease | 60s 心跳续约 |
| SSE 轮询 / keepalive | 300ms / 15s |
| token 预算预警 | 50000（80%） |
| BKT 门控 | mastered 0.95 / weak 0.6 / 衰减 7 天 10% |
| 对话压缩 | 触发 24 条、保留 14、15/15/70 预算 |
