> **状态：已归档（2026-08-13）**。本文为历史决策/过程文档，保留供演进上下文参考；当前实现以 `docs/ARCHITECTURE.md` 与最新源码为准。

# Cortex 秋招最终产品收尾 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use `executing-plans` to implement this plan task-by-task. 用户要求不走 TDD，所有测试集中在 M9 执行；M0-M8 只做静态自检和接口契约核对。全部工作完成后只创建一次最终 commit，不 push，不添加 Co-authored-by。

**Goal:** 在保留现有全部功能的前提下，把 Cortex 完成成可长期真实使用、可私有部署、可评测和可恢复的“本地优先自适应 AI 面试与学习教练”，并形成与 `ai-resume-analyzer`、`cr-agent` 明确区分的秋招项目。

**Architecture:** 产品主控制链路改为 `LearningEvent -> EvidenceLedger -> LearningState -> PolicyEngine -> Intervention -> Action -> NewEvent`。LangGraph 和现有 Worker 保留，但降级为受约束的 Capability 执行层；数据库 Job、JobEvent、Outbox 和领域事件才是长期任务与业务状态的事实源。系统同时支持 `desktop` 本地单用户模式和 `web_private` 私有多用户模式，二者共享 Workspace 数据边界。

**Tech Stack:** Python 3.12、FastAPI、SQLAlchemy 2 async、SQLite/PostgreSQL、LangGraph 1.2、ChromaDB、FSRS、BKT、React 19、TypeScript、Vite、Radix UI、React Flow、Recharts、Docker Compose、Nginx、OpenTelemetry-compatible tracing。

---

## 1. 最终产品定义

### 1.1 一句话定位

> Cortex 是一个本地优先的自适应 AI 面试与学习教练：它把简历、岗位要求、面试回答、测验、复习和讲解沉淀为可追溯证据，持续更新能力状态，并通过可确认的训练干预形成长期闭环。

### 1.2 正式使用场景

1. 用户创建求职或学习目标，录入简历、JD、时间预算和验收标准。
2. Cortex 生成路线与今日行动，用户可编辑并确认。
3. 用户通过 Coach Chat、模拟面试、自测、FSRS 复习和费曼讲解完成训练。
4. 每次回答产生带来源、评分依据和置信度的 Evidence。
5. 确定性状态投影更新 Mastery、Blindspot、Review Queue 和 Progress。
6. PolicyEngine 提出下一步干预，用户接受、拒绝、延期或撤销。
7. 被接受的干预创建真实 Task/Review/Capability Job；结果重新进入事件账本。
8. 用户可以搜索、导出、备份、恢复和审计自己的完整数据。

### 1.3 非 Demo 标准

- 刷新页面、断开 SSE、重启后端后，长任务与业务状态不丢失。
- 题目展示阶段无法从 API 获得标准答案。
- 重复提交和重复消费不会创建重复任务或副作用。
- desktop 模式可完全本地运行；web_private 模式有身份认证和 workspace 数据隔离。
- 所有核心页面具有 loading、empty、error、offline、retry 和 permission 状态。
- 上传、Provider、导出、备份、删除和网络请求有安全边界。
- 关键 AI 结论可追溯到 Evidence、Prompt/Capability 版本和模型调用。
- 有真实离线评测集、故障注入结果、统一测试报告和部署文档。

## 2. 功能不删减下的信息架构

所有现有功能保留，但投入时间按用户频率分配。

### A 级核心闭环：55%

| 页面 | 路由 | 最终职责 |
|---|---|---|
| Coach Chat | `/` | 与教练对话、选择资料、触发受控能力、查看引用和下一步行动 |
| Today | `/dashboard` | 今日任务、待复习、待确认干预、最近进展和继续上次活动 |
| Interview | `/interview` | 简历/JD 驱动的模拟面试、连续追问、反馈、证据和训练建议 |
| Tasks | `/tasks` | start/continue/skip/postpone/undo、任务 deep-link、完成证据 |
| Progress | `/insights` | Mastery、Blindspot、趋势、证据置信度和干预效果 |

### B 级学习与知识工具：30%

| 页面 | 路由 | 最终职责 |
|---|---|---|
| Roadmap | `/roadmap` | 目标、路线版本、阶段、依赖、审批和调整理由 |
| Quiz | `/quiz` | AssessmentSession、自适应难度、提交后评分与下一步 |
| Revision | `/revision` | FSRS 队列、负荷上限、评级、延期和复习来源 |
| Feynman | `/feynman` | 讲解、追问、证据校验、迁移门控 |
| Materials | `/materials` | 上传、解析、索引、来源、引用、删除与恢复 |
| Skill Graph | `/skills` | 技能关系、Mastery 投影、证据数量与不确定性 |

### C 级高级工具：15%

| 页面 | 路由 | 最终职责 |
|---|---|---|
| Automation Runs | `/agent` | 原 Agent Studio；查看 Job、Capability、成本、事件和失败恢复 |
| Export | `/export` | JSON/CSV/PDF/Obsidian/备份、预览、审计和恢复 |
| Settings | `/settings` | Provider、模型、预算、隐私、账户、Workspace 和系统诊断 |

导航调整：A 级显示在一级导航；B 级归入“练习”和“知识”；C 级进入用户菜单或“高级”。页面和 API 均保留，禁止删除现有功能来伪造收敛。

## 3. 最终架构边界

```mermaid
flowchart TB
  UI[React Product Surfaces] --> API[FastAPI Command and Query API]
  API --> Actor[ActorContext + Workspace Scope + Idempotency]
  Actor --> LR[LearningRuntime]
  Actor --> AR[AssessmentRuntime]
  Actor --> IR[InterviewRuntime]
  Actor --> CR[ContentRuntime]
  LR --> TX[Domain Transaction]
  AR --> TX
  IR --> TX
  CR --> TX
  TX --> Ledger[LearningEvent + EvidenceLedger]
  TX --> Outbox[OutboxMessage]
  Ledger --> Projector[Mastery / Blindspot / Task / Progress Projectors]
  Projector --> Policy[Deterministic PolicyEngine]
  Policy --> Proposal[InterventionProposal]
  Proposal --> Approval[Accept / Reject / Defer / Undo]
  Approval --> Job[Durable CapabilityJob]
  Outbox --> Worker[DB-backed Worker]
  Worker --> Capability[Constrained Capability]
  Capability --> LangGraph[Optional LangGraph Adapter]
  Capability --> Result[Structured CapabilityResult]
  Result --> Ledger
  Job --> JobEvent[Persistent JobEvent]
  JobEvent --> SSE[Resumable SSE Projection]
```

### 3.1 五个深模块

```python
class LearningRuntime:
    async def record_evidence(self, command: RecordEvidence) -> EvidenceResult: ...
    async def decide_intervention(self, command: DecideIntervention) -> InterventionResult: ...
    async def get_state(self, workspace_id: int, subject: str) -> LearningStateView: ...

class AssessmentRuntime:
    async def create_session(self, command: CreateAssessment) -> AssessmentView: ...
    async def present_question(self, command: PresentQuestion) -> QuestionView: ...
    async def submit_answer(self, command: SubmitAnswer) -> AttemptResult: ...
    async def finish_session(self, command: FinishAssessment) -> AssessmentSummary: ...

class InterviewRuntime:
    async def create_session(self, command: CreateInterview) -> InterviewView: ...
    async def submit_turn(self, command: SubmitInterviewTurn) -> InterviewTurnResult: ...
    async def finish_session(self, command: FinishInterview) -> InterviewSummary: ...

class CapabilityRuntime:
    async def enqueue(self, command: EnqueueCapability) -> JobView: ...
    async def cancel(self, job_id: int, actor: ActorContext) -> JobView: ...
    async def retry(self, job_id: int, actor: ActorContext) -> JobView: ...
    async def recover_stale(self) -> int: ...

class ContentRuntime:
    async def start_ingestion(self, command: StartIngestion) -> JobView: ...
    async def get_status(self, material_id: int, actor: ActorContext) -> IngestionView: ...
    async def delete_material(self, command: DeleteMaterial) -> DeleteResult: ...
```

### 3.2 Capability 契约

```python
class Capability(Protocol):
    spec: CapabilitySpec

    async def execute(
        self,
        request: BaseModel,
        context: CapabilityContext,
    ) -> CapabilityResult: ...


class CapabilitySpec(BaseModel):
    name: str
    version: str
    input_schema: type[BaseModel]
    output_schema: type[BaseModel]
    allowed_tools: tuple[str, ...]
    timeout_seconds: int
    token_budget: int
    side_effect: Literal["none", "proposal", "external"]
```

Capability 不能拿到 SQLAlchemy Session、Provider 明文密钥或任意写库句柄。它只读取版本化快照并返回结构化结果；业务写入由 Runtime 在事务内完成。

### 3.3 现有 Worker 迁移映射

| 现有 Worker/Service | 新 Capability | 是否允许 LangGraph |
|---|---|---|
| `researcher` | `ResearchLearningPath` | 是，单能力内部可多步骤 |
| `planner` | `BuildStudyPlan` | 是，消费研究结果 |
| `pattern_miner` | `MineLearningPatterns` | 否，优先确定性聚类 + 可选解释 |
| `mastery_judge` | `InterpretAssessmentEvidence` | 是，但不能直接更新 Mastery |
| `meta_coach` | `ProposePolicyRevision` | 是，输出草案后人工确认 |
| `stats` | `SummarizeProgress` | 否，确定性查询 |
| `vault` | `PrepareExport` | 否，副作用由 ExportRuntime 执行 |
| `quiz_generator` | `GenerateQuestions` | 是 |
| `quiz_grader` | `EvaluateAnswer` | 是，必须返回 rubric/evidence/confidence |
| `material_generator` | `GenerateMaterial` | 是 |

## 4. 数据与部署决策

### 4.1 正式运行模式

- `desktop`：SQLite + 本地文件 + ChromaDB；首次启动自动创建 Local Owner 和默认 Workspace，仅允许 loopback。
- `web_private`：PostgreSQL 推荐；Email/Password + JWT，关闭公开注册，由 owner 邀请用户；文件默认本地 volume，可切换 S3/MinIO。
- 两种模式共享 `User/Workspace/Membership` 数据模型和 Repository scope，禁止维护两套业务逻辑。

### 4.2 必须新增的数据模型

| 模型 | 关键字段 |
|---|---|
| `User` | email、password_hash、status、created_at |
| `Workspace` | name、mode、owner_id、retention_policy |
| `Membership` | user_id、workspace_id、role |
| `AuthSession` | refresh_token_hash、expires_at、revoked_at |
| `LearningEvent` | workspace_id、event_id、type、schema_version、correlation_id、causation_id、idempotency_key、payload |
| `LearningEvidence` | workspace_id、event_id、subject、kind、value、confidence、provenance、observed_at |
| `LearningStateSnapshot` | subject、version、mastery、uncertainty、projected_from_event_id |
| `InterventionProposal` | source_event_id、action_payload、status、decision_reason、task_id、decided_at |
| `OutboxMessage` | aggregate、event_type、payload、available_at、claimed_at、processed_at、attempt |
| `AssessmentSession` | workspace_id、subject、mode、status、started_at、completed_at |
| `QuestionPresentation` | session_id、question_id、sequence、status；响应永不包含 answer |
| `AssessmentAttempt` | presentation_id、answer、score、rubric、feedback、confidence、evidence_id |
| `InterviewSession` | workspace_id、target_id、resume_material_id、jd_material_id、status、difficulty |
| `InterviewTurn` | session_id、question、answer、evaluation、evidence_id、followup_reason |
| `CapabilityJob` | workspace_id、capability、status、request、result、idempotency_key、lease、attempt |
| `CapabilityJobEvent` | job_id、sequence、event_type、payload、created_at |
| `CapabilityInvocation` | job_id、capability_version、input/output snapshot、latency、tokens、trace_id |
| `TaskAction` | task_id、action、reason、previous_state、new_state、idempotency_key |

### 4.3 数据库策略

- 使用 Alembic 取代 `create_all + 手写 ALTER` 双重所有权。
- 首个 Alembic revision 以当前 SQLite schema 为 baseline；后续 revision 增加身份、workspace、assessment、runtime、outbox 和 interview 表。
- 所有列表接口 cursor pagination，默认 30、最大 100。
- Repository 方法必须显式接收 `workspace_id`；Router 不直接拼接全局 SQL 查询。
- SQLite 开启 WAL/foreign_keys/busy_timeout；PostgreSQL 使用连接池和事务隔离默认值。

## 5. 执行规则

- 保留当前用户已有修改：`frontend/tsconfig.app.tsbuildinfo` 与 `.runtime-logs/` 不纳入提交。
- 已新增但未接线的 `backend/models/assessment.py`、`backend/models/runtime.py` 分别作为 M3/M4 起点，不宣称已完成。
- 不删除任何现有页面、Router、Service 或导出类型；迁移采用 adapter + deprecation 注释，最终清除无引用旧主链路。
- M0-M8 不运行全量测试；可做类型/语法级静态核对，但统一测试只在 M9 执行。
- 所有数据库写操作有事务边界、幂等键和审计事件。
- 所有 AI 输出有 Pydantic schema、模型/Prompt/Capability 版本和降级标记。
- 全部完成后只创建一个 commit：`feat: complete evidence-driven adaptive coaching platform`。

## 6. 里程碑与可执行任务

### M0：冻结产品契约与架构（1 天）

**Files:**

- Create: `docs/adr/001-product-boundary.md`
- Create: `docs/adr/002-evidence-driven-runtime.md`
- Create: `docs/adr/003-deployment-and-identity.md`
- Create: `docs/DEMO_SCRIPT.md`
- Modify: `README.md`
- Modify: `docs/ARCHITECTURE.md`
- Modify: `tasks/resume-focused-todo.md`

- [ ] 将产品名词统一为 Goal、Today、Interview、Evidence、Intervention、Capability Run。
- [ ] 写明 Cortex 与 `ai-resume-analyzer`、`cr-agent` 的能力边界和禁止重叠的叙事。
- [ ] 固定 desktop/web_private 两种正式模式和不做公开 SaaS 的边界。
- [ ] 固定 3 分钟完整体验与 90 秒面试演示脚本。
- [ ] 更新 README 架构图，移除 Supervisor 作为产品主架构的描述。

**Gate:** README、ADR、架构图、导航名词和 API 资源名一致；计划后续不再改变主架构。

### M1：数据库、身份和 Workspace 边界（3 天）

**Files:**

- Create: `backend/alembic.ini`
- Create: `backend/alembic/env.py`
- Create: `backend/alembic/versions/0001_baseline.py`
- Create: `backend/alembic/versions/0002_identity_runtime.py`
- Create: `backend/models/identity.py`
- Create: `backend/schemas/auth.py`
- Create: `backend/core/security.py`
- Create: `backend/core/actor.py`
- Create: `backend/repositories/`
- Create: `backend/routers/auth.py`
- Modify: `backend/core/config.py`
- Modify: `backend/core/database.py`
- Modify: `backend/main.py`
- Modify: all `backend/models/*.py` user-owned tables
- Modify: all `backend/routers/*.py` data queries

- [ ] 引入 Alembic，将现有 schema 标记为 baseline，不破坏当前本地数据库。
- [ ] 新增 User、Workspace、Membership、AuthSession；密码使用 Argon2id。
- [ ] 实现短期 access token + 轮换 refresh token；refresh token 只存 hash。
- [ ] desktop 自动创建 Local Owner；web_private 关闭公开注册并提供 owner invite。
- [ ] 为目标、计划、任务、会话、材料、测验、证据、Agent/Job、导出等表补 `workspace_id`。
- [ ] 建立 `ActorContext` 和 Repository scope，禁止通过猜 ID 跨 workspace 访问。
- [ ] `database_url` 改为可配置，支持 SQLite 与 PostgreSQL async driver。
- [ ] `/api/export/backup` 只导出当前 workspace，危险操作写审计日志。

**Gate:** desktop 无额外配置可启动；web_private 未认证返回 401；用户 A 无法读取、修改、导出用户 B 的任何资源。

### M2：事件账本、证据投影与干预事务（3 天）

**Files:**

- Modify: `backend/models/learning_event.py`
- Modify: `backend/models/intervention.py`
- Create: `backend/models/outbox.py`
- Create: `backend/models/learning_state.py`
- Create: `backend/services/learning/runtime.py`
- Create: `backend/services/learning/projector.py`
- Modify: `backend/services/learning/event_bus.py`
- Modify: `backend/services/learning/evidence.py`
- Modify: `backend/services/learning/state.py`
- Modify: `backend/services/learning/policy.py`
- Modify: `backend/routers/learning.py`
- Modify: `backend/routers/tasks.py`
- Modify: `backend/models/target.py`

- [ ] 扩展 LearningEvent：schema/correlation/causation/idempotency/workspace。
- [ ] 扩展 Evidence：置信度、来源类型、观察时间、rubric 与 provenance。
- [ ] Projector 从事件重建 Mastery、Blindspot、Task 和 Progress 读模型。
- [ ] `decide_intervention` 在一个事务写 Proposal decision、Task/Review、Event、Outbox。
- [ ] 支持 accept/reject/defer/undo；每个动作记录原因和 TaskAction。
- [ ] 任务支持 start/continue/skip/postpone/undo；完成后写新 Evidence。
- [ ] Outbox consumer 使用 DB lease；重复消费由 idempotency key 拦截。
- [ ] 保留现有 BKT/FSRS，自 `LearningStateSnapshot` 读取并写投影，不直接消费任意 LLM 文本。

**Gate:** `weak answer -> proposal -> accept -> task -> complete -> state changed` 可通过事件 replay 完整重建；重复请求不会重复创建任务。

### M3：可信 Assessment 与自适应 Interview（4 天）

**Files:**

- Complete: `backend/models/assessment.py`
- Create: `backend/models/interview.py`
- Create: `backend/schemas/assessment.py`
- Create: `backend/schemas/interview.py`
- Create: `backend/services/assessment/runtime.py`
- Create: `backend/services/interview/runtime.py`
- Create: `backend/services/interview/profile_builder.py`
- Create: `backend/routers/assessment.py`
- Create: `backend/routers/interview.py`
- Modify: `backend/routers/quiz.py`
- Modify: `backend/services/quiz_generator.py`
- Modify: `backend/services/quiz_grader.py`
- Create: `frontend/src/pages/Interview.tsx`
- Create: `frontend/src/features/interview/`
- Modify: `frontend/src/App.tsx`
- Modify: `frontend/src/api.ts`
- Modify: `frontend/src/types.ts`

- [ ] 建立 AssessmentSession、QuestionPresentation、AssessmentAttempt 状态机。
- [ ] `/quiz/generate` 和 present 接口永不返回 answer/explanation/rubric secret。
- [ ] 重复提交同一 presentation 返回原 AttemptResult，不重复评分。
- [ ] 提交后返回 score、rubric breakdown、feedback、confidence、evidence sources 和正确答案。
- [ ] 建立 InterviewSession/Turn；输入目标、简历 Material 和 JD Material。
- [ ] Profile Builder 抽取能力维度与证据，每个推断标注来源和置信度。
- [ ] 首问由岗位要求与最弱待验证能力决定；后续问题消费前一轮 Evidence 和 LearningState。
- [ ] 反馈固定为事实证据、能力判断、置信度、改进建议、下一步动作。
- [ ] 连续三轮后动态调整难度与追问方向；低置信度显示“待验证”。
- [ ] Interview 完成后生成 InterventionProposal，而不是直接创建学习计划。

**Gate:** 用户可在一个正式 Session 中完成至少三轮面试；答案不泄露；问题、反馈、任务和状态变化都有证据来源。

### M4：Durable Capability Runtime（4 天）

**Files:**

- Complete: `backend/models/runtime.py`
- Rewrite: `backend/services/learning/capabilities.py`
- Create: `backend/services/capability/contracts.py`
- Create: `backend/services/capability/registry.py`
- Create: `backend/services/capability/runtime.py`
- Create: `backend/services/capability/worker.py`
- Create: `backend/services/capability/adapters/`
- Create: `backend/routers/jobs.py`
- Modify: `backend/services/agent/graph.py`
- Modify: `backend/services/agent/runner.py`
- Modify: `backend/services/agent/workflow.py`
- Modify: `backend/services/agent/workers/*.py`
- Modify: `backend/routers/agent.py`
- Modify: `backend/main.py`

- [ ] 实现 CapabilitySpec、Context、Result、Error、TokenUsage 和 side-effect contract。
- [ ] 把现有七个 Worker 与生成/判卷服务包装成 Capability adapter。
- [ ] 新请求只通过 CapabilityRegistry 选择能力，不再进入全局 `INTENT_PLAN`。
- [ ] 需要多个步骤的能力可在 adapter 内使用 LangGraph；只有无数据依赖的能力允许并行。
- [ ] Job 状态支持 queued/running/awaiting_approval/succeeded/failed/cancelled/recoverable。
- [ ] JobEvent sequence 单调递增；SSE 使用 `Last-Event-ID`/cursor 从数据库恢复。
- [ ] 实现 lease、heartbeat、timeout、cancel、retry、stale recovery、token budget 和 max attempts。
- [ ] 移除新业务对 `ACTIVE_RUNS` 的依赖；旧 Agent API 转发到 JobRuntime 并标记 compatibility。
- [ ] CapabilityInvocation 记录 input/output snapshot、版本、latency、token、trace 和失败分类。

**Gate:** worker 进程重启、浏览器断线、重复 enqueue、LLM timeout 都不会丢 Job 或重复副作用；同一 Capability 可被 API、LearningRuntime 和离线评测调用。

### M5：现有业务功能全部接入闭环（3 天）

**Files:**

- Modify: `backend/routers/conversations.py`
- Modify: `backend/services/conversation_compressor.py`
- Modify: `backend/routers/plans.py`
- Modify: `backend/services/plan_generator.py`
- Modify: `backend/routers/feynman.py`
- Modify: `backend/services/feynman_evaluator.py`
- Modify: `backend/routers/revision.py`
- Modify: `backend/services/fsrs_service.py`
- Modify: `backend/routers/materials.py`
- Modify: `backend/services/uploaded_materials.py`
- Modify: `backend/services/rag/index.py`
- Modify: `backend/routers/export.py`
- Modify: `backend/services/obsidian_exporter.py`
- Modify: `backend/routers/reports.py`
- Modify: `backend/routers/policies.py`

- [ ] Chat 消息、附件、引用和 Capability 调用共享统一 timeline；支持搜索、归档、删除和取消。
- [ ] Roadmap 引入 PlanVersion、生成理由、diff、审批、激活与回滚。
- [ ] Feynman 结果写 Evidence；迁移探针通过 Policy 提出，不能直接宣称掌握。
- [ ] FSRS 复习支持 workload cap、来源、评级、延期和撤销；每次 rating 写 Event。
- [ ] Materials 采用 ingestion job：uploaded/parsing/indexing/ready/failed/deleting。
- [ ] 上传使用 UUID object key、MIME sniff、扩展名白名单、大小/页数/解压限制；同名不覆盖。
- [ ] 删除 Material 时对 DB、原文件、chunk、vector index 做可重试对账。
- [ ] Export 先生成预览与 manifest，确认后才写文件；备份可校验和恢复。
- [ ] Policy versioning 保留现有 Reflexion，但模型只能提出草案，启用与回滚由命令完成。

**Gate:** 现有每个页面背后的业务功能都能产生或消费 Event/Evidence；没有孤立的“点按钮只改状态”假闭环。

### M6：完整产品级前端（5 天）

**Files:**

- Modify: `frontend/src/components/layout/nav.ts`
- Modify: `frontend/src/components/layout/AppShell.tsx`
- Modify: `frontend/src/pages/*.tsx`
- Create: `frontend/src/features/assessment/`
- Create: `frontend/src/features/interview/`
- Create: `frontend/src/features/jobs/`
- Create: `frontend/src/features/evidence/`
- Create: `frontend/src/lib/query.ts`
- Create: `frontend/src/lib/errors.ts`
- Modify: `frontend/src/api.ts`
- Modify: `frontend/src/types.ts`
- Split: `frontend/src/App.css` into `frontend/src/styles/`
- Modify: `frontend/package.json`

- [ ] 按 A/B/C 分级重组导航，全部原页面和路由继续可达。
- [ ] 使用 TanStack Query 管理 server state、缓存、失效、重试和 offline 状态。
- [ ] API client 增加 access token、refresh、timeout、AbortSignal、typed error、request ID 和 idempotency key。
- [ ] Chat 完成多会话搜索/归档/删除、附件逐消息选择、停止服务端 Job、流恢复与引用查看。
- [ ] Today 提供唯一主行动、继续上次活动、待复习、待确认干预和逾期任务。
- [ ] Interview 提供准备、进行中、反馈、证据和完成总结五种状态。
- [ ] Tasks 每种 action 有原因、日期、undo 和工具 deep-link。
- [ ] Progress/Skills/Insights 的数值都显示样本数、时间窗、置信度和来源。
- [ ] Roadmap、Quiz、Revision、Feynman、Materials、Export、Settings 补完整成功/失败/空状态。
- [ ] Agent Studio 改名 Automation Runs，展示 Job timeline、Capability、成本、retry/cancel/recover。
- [ ] Radix Dialog/Popover/Dropdown 处理焦点锁定、Esc、焦点返回；危险操作必须确认。
- [ ] 360/390/768/1024/1440 响应式；44px 触控目标；键盘可完成核心闭环。
- [ ] 保留当前视觉设计资产，统一 token、spacing、motion、skeleton、toast 和错误组件。

**Gate:** 新用户 3 分钟内完成一次有效闭环；所有页面可达、可理解、可恢复；移动端无横向溢出和不可关闭遮罩。

### M7：安全、配置、部署与运维（3 天）

**Files:**

- Create: `backend/core/middleware.py`
- Create: `backend/core/ssrf.py`
- Create: `backend/core/secrets.py`
- Modify: `backend/services/llm/client.py`
- Modify: `backend/models/provider.py`
- Modify: `backend/routers/llm.py`
- Modify: `backend/routers/materials.py`
- Modify: `backend/main.py`
- Modify: `docker-compose.yml`
- Modify: `backend/Dockerfile`
- Modify: `frontend/Dockerfile`
- Modify: `frontend/nginx.conf`
- Create: `docker-compose.postgres.yml`
- Create: `.env.example`
- Modify: `docs/DEPLOYMENT.md`
- Create: `docs/RUNBOOK.md`

- [ ] Provider key 使用 master key 加密信封或环境 secret，列表接口永不返回明文。
- [ ] base_url 只允许 http/https；拒绝 localhost、loopback、link-local、RFC1918、metadata 地址和 DNS rebinding。
- [ ] 增加 TrustedHost、CSP、X-Content-Type-Options、Referrer-Policy、Permissions-Policy；HTTPS 模式加 HSTS。
- [ ] 为登录、聊天、上传、Provider test、Agent enqueue 增加限流和 body size 限制。
- [ ] 日志脱敏 Authorization、API key、Prompt 原文中的敏感字段和上传内容。
- [ ] Compose 增加 healthcheck、restart、graceful shutdown、只暴露 Nginx、volume、资源边界。
- [ ] 提供 SQLite local profile 和 PostgreSQL web_private profile；启动时校验危险默认配置。
- [ ] Runbook 覆盖备份、恢复、升级、迁移失败、Job 堵塞、磁盘满、Provider 故障和回滚。

**Gate:** 默认配置不会把无认证 API、明文密钥或内部网络请求能力暴露到公网；备份恢复和容器重启有文档化路径。

### M8：领域评测、Replay 与可观测性（3 天）

**Files:**

- Create: `backend/evaluations/interview_cases.json`
- Create: `backend/evaluations/intervention_cases.json`
- Create: `backend/evaluations/fault_cases.json`
- Create: `backend/services/evaluation/interview.py`
- Create: `backend/services/evaluation/intervention.py`
- Create: `backend/services/evaluation/metrics.py`
- Create: `backend/scripts/evaluate_learning_loop.py`
- Create: `backend/scripts/replay_learning_events.py`
- Create: `backend/scripts/inject_runtime_faults.py`
- Create: `backend/core/telemetry.py`
- Modify: `backend/services/llm/client.py`
- Create: `docs/EVALUATION.md`

- [ ] 建立至少 40 条脱敏案例，覆盖 Python/Agent/RAG/系统设计/项目追问及强弱回答。
- [ ] 每条案例含 subject、question、answer、human rubric、evidence spans、expected follow-up 和 expected intervention。
- [ ] 指标固定为评分一致性、证据覆盖率、追问相关性、干预合理率、重复副作用率、replay 一致率。
- [ ] 运行时指标记录 latency、tokens、cost estimate、error category、queue delay 和 recovery result。
- [ ] 注入 timeout、invalid JSON、duplicate delivery、worker restart、SSE reconnect、proposal reject 和 DB busy。
- [ ] Replay 从事件重建 LearningState 与 Intervention，输出 hash 对比。
- [ ] 可选启用 Langfuse/OpenTelemetry；关闭外部观测时项目仍完整工作。
- [ ] 报告同时给出 deterministic baseline 与 LLM-assisted 结果，不虚构提升数字。

**Gate:** 评测命令可重复运行并输出 JSON/Markdown；任一业务结论可定位到 event/evidence/job/capability/model version。

### M9：最终统一测试与修复（4 天）

用户要求所有实现完成后再统一测试。本里程碑首次执行全量自动化验证，并修复所有失败。

**Backend tests to create/update:**

- `backend/tests/test_auth_workspace.py`
- `backend/tests/test_assessment_sessions.py`
- `backend/tests/test_interview_runtime.py`
- `backend/tests/test_learning_transaction.py`
- `backend/tests/test_outbox_idempotency.py`
- `backend/tests/test_capability_runtime.py`
- `backend/tests/test_job_recovery.py`
- `backend/tests/test_upload_security.py`
- `backend/tests/test_ssrf.py`
- `backend/tests/test_event_replay.py`
- existing `backend/tests/test_*.py`

**Frontend tests to create:**

- `frontend/src/**/*.test.tsx` using Vitest + Testing Library
- `frontend/e2e/core-loop.spec.ts`
- `frontend/e2e/interview.spec.ts`
- `frontend/e2e/job-recovery.spec.ts`
- `frontend/e2e/accessibility.spec.ts`

**Commands:**

```powershell
cd D:\Project\career-coach-agent\backend
uv sync --frozen
uv run ruff check .
uv run pyright
uv run pytest -q --cov=. --cov-report=term-missing --cov-fail-under=85
uv run python scripts/evaluate_learning_loop.py
uv run python scripts/inject_runtime_faults.py
```

```powershell
cd D:\Project\career-coach-agent\frontend
npm ci
npm run lint
npm run typecheck
npm run test -- --run
npm run build
npx playwright test
```

```powershell
cd D:\Project\career-coach-agent
docker compose config
docker compose build
docker compose up -d
backend\.venv\Scripts\python.exe backend\scripts\smoke.py
docker compose down
```

**Required pass criteria:**

- Backend coverage >= 85%；核心 Runtime/Policy/Idempotency 分支 >= 90%。
- Frontend unit、typecheck、build、Playwright 全绿。
- axe 核心页面无 critical/serious violation。
- 40 条评测集完整运行，结果写入版本化报告。
- 重启、重复消息、LLM timeout、SSE 重连、DB busy 不损坏状态。
- SQLite desktop 与 PostgreSQL web_private 都完成 smoke test。
- `npm audit --omit=dev` 与 Python 依赖扫描无已知 critical/high 未说明漏洞。

### M10：项目交付、简历材料与最终提交（2 天）

**Files:**

- Rewrite: `README.md`
- Create: `docs/PROJECT_STORY.md`
- Create: `docs/INTERVIEW_QA.md`
- Create: `docs/TEST_REPORT.md`
- Create: `docs/RELEASE_CHECKLIST.md`
- Update: `docs/DEMO_SCRIPT.md`
- Update: `docs/ARCHITECTURE.md`
- Update: `docs/EVALUATION.md`
- Update: `tasks/resume-focused-todo.md`

- [ ] README 包含真实产品截图、架构图、快速启动、部署模式、评测结果和限制。
- [ ] PROJECT_STORY 解释问题、关键取舍、失败方案、架构迁移和三项目差异。
- [ ] INTERVIEW_QA 覆盖 Event sourcing、Outbox、幂等、BKT/FSRS、Capability、LangGraph、SSE、评测、安全和数据库取舍。
- [ ] TEST_REPORT 记录确切命令、环境、通过数量、覆盖率、评测指标和已知限制。
- [ ] RELEASE_CHECKLIST 完成数据备份、secret scan、license/NOTICE、seed、clean install 和恢复演练。
- [ ] 提供 90 秒版本与 5 分钟版本演示脚本。
- [ ] 清理生成文件，不动用户已有 `.runtime-logs/` 与 `frontend/tsconfig.app.tsbuildinfo`。
- [ ] 只 stage 本计划范围文件，展示结构化提交摘要。
- [ ] 创建一个最终 commit：`feat: complete evidence-driven adaptive coaching platform`。
- [ ] 不 push，不添加 Co-authored-by。

**Gate:** 从空环境按 README 能启动、登录/本地进入、导入数据、完成面试闭环、查看证据、重启恢复并导出；简历中的每个指标都能在 TEST_REPORT/EVALUATION 中找到证据。

## 7. 最终验收矩阵

| 能力 | 用户验收 | 工程验收 | 简历证据 |
|---|---|---|---|
| 长期学习闭环 | 训练结果改变下一步任务 | Event replay hash 一致 | 闭环时序图 |
| 自适应面试 | 三轮问题随证据变化 | 评测集追问相关性 | 录屏 + 案例 |
| Capability Runtime | 任务可取消/重试/恢复 | 重启与重复投递不重复副作用 | Job 状态机 |
| 可解释决策 | 每个判断有来源/置信度 | Evidence coverage 指标 | Evidence 页面 |
| 本地优先 | 无云服务可运行 | desktop smoke | Docker/本地启动 |
| 私有 Web | 登录与 workspace 隔离 | 越权测试 | 安全设计说明 |
| 全功能产品 | 所有现有页面可用 | E2E 覆盖全部主流程 | 产品截图集 |
| AI 工程质量 | 失败可降级、成本可追踪 | fault injection + telemetry | 评测报告 |

## 8. 三项目最终区分

| 项目 | 一句话 | 主架构 | 最强面试维度 |
|---|---|---|---|
| `ai-resume-analyzer` | Agentic RAG 求职内容平台 | 检索/重排/反思/工具循环 | RAG、MCP、全栈与基础设施 |
| `cr-agent` | 多 Agent 代码审查平台 | request-scoped Supervisor-Worker | 并行编排、容错、Judge 评测 |
| Cortex | 长期自适应面试与学习教练 | Event/Evidence/State/Policy + Capability Runtime | 领域建模、长期状态、决策闭环、replay |

简历中禁止把 Cortex 写成“多个 Agent 协同完成学习规划”。推荐描述：

> 设计 Evidence-driven Capability Runtime，将面试、测验、复习和讲解统一为可追溯学习事件；通过 BKT/FSRS 状态投影与确定性 Policy 生成可确认干预，并以数据库 Job/Outbox 实现断点恢复、幂等消费和事件 replay。

## 9. 工期与停止条件

按现有代码基础、每天 8—10 小时估算：32—38 个有效开发日。时间投入：后端领域与运行时 40%，前端与全页面收尾 25%，安全部署 10%，评测可观测 10%，统一测试修复 10%，文档简历 5%。

执行期间只有以下情况允许修改本计划：

- 现有数据无法安全迁移；
- 依赖或许可证阻止实现；
- 统一测试发现架构级缺陷；
- 用户明确改变产品定位或部署边界。

除此之外不再增加新页面、新 Agent 类型、新协议或公开 SaaS 能力。所有 M0-M10 Gate 通过后，项目才算一次性完整收尾。
