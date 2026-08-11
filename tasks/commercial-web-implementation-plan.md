# Cortex 私有 Web Beta 商业化改造实施方案

> 版本：2026-08-10；状态：待实施；默认以 1 名全栈工程师、私有单用户 Web Beta 为目标。
>
> 本方案是可执行的总计划，不是“上线后再补”的愿景清单。每个里程碑都能独立验证、回退和演示。

## 0. 决策、边界与成功标准

### 0.1 本次采用的发布路线

**采用路线 A：私有单用户 Web Beta。** 用户通过身份认证网关访问，应用数据只属于一个受保护的个人 workspace；不公开裸 API，不声称支持多人协作或 SaaS。

理由：当前系统的数据模型是单例/global scope，直接补一个登录页不会形成租户隔离。先把学习闭环与运行可靠性做实，才能得到有说服力的作品和可用产品。

公开多租户是路线 B，作为 Beta 验证后独立项目启动。其门槛是 `User + Workspace + Membership + repository scope` 完成，并以越权测试为发布条件；不能和路线 A 混搭上线。

### 0.2 产品承诺

用户只应感知一个核心承诺：**每天打开 Cortex，能清楚知道下一步做什么；做完后，系统能基于可信证据安排下一次复习，而不是制造更多页面。**

北极星指标：完成一次“推荐动作 → 练习 → 反馈 → 生成/确认补救任务”的 7 日闭环用户占比。

首个 Beta 的辅助指标：

- 首日完成首个学习动作的比例 ≥ 70%。
- 每周至少完成 3 次有效学习动作的激活用户比例 ≥ 40%。
- 已批准干预在 24 小时内被实际执行或显式跳过的比例 ≥ 80%。
- Agent Job 的重复副作用率 = 0；可恢复 Job 成功恢复率 ≥ 95%。
- P0 安全回归中跨边界访问、答案泄露、SSRF、删除残留全部为 0。

### 0.3 明确不做

- 不在 Beta 实现多人分享、团队计费、市场化角色权限、社交排行。
- 不允许 LLM 自主改计划、建任务、删除资料；所有副作用由确定性 command 或用户确认触发。
- 不再为“展示多 Agent”新增普通用户入口；Agent 运行记录只服务于可解释性与调试。
- 不在 UI 中展示伪精确的掌握度或“长期盲区”；证据不足时明确显示“待验证”。

## 1. 商业产品借鉴转化为产品规则

| 借鉴对象 | 可验证做法 | Cortex 的转化 | 明确不照搬 |
| --- | --- | --- | --- |
| ChatGPT Projects | 一个长期项目聚合 chats、files、instructions；文件可预览、下载、删除 | 引入 **Learning Workspace**：一个活跃目标绑定资料、对话和偏好；附件有来源、作用范围、预览与删除语义 | 不复制其对话界面；不把所有历史附件默认塞进每次提问 |
| Duolingo Learning Path + Practice Hub | 主路径推进新内容；错误与专项练习在独立 Practice 区按需进入 | 首页只显示“今日下一步”；错题、复习、Feynman 进入“练习中心”，并说明推荐原因 | 不做 XP、排行榜、连续打卡绑架；不把游戏化当学习证据 |
| Linear 的工作流心智模型 | 状态、归属、历史与下一动作稳定，用户能预期操作结果 | Task 有受限状态机、原因、时间、撤销与活动记录；不接受任意字符串状态 | 不把学习任务变成项目管理表格 |
| 金融/云产品的高风险操作习惯 | 删除、导出、密钥和异步作业都有确认、进度、审计与恢复路径 | 所有不可逆操作展示影响范围；备份/导出不隐式写 Vault；长作业有取消、重试和事件记录 | 不增加冗长弹窗；低风险操作保留 Undo 即可 |

参考：ChatGPT Projects 的工作区将对话、文件和指令聚合，且文件支持预览、下载、删除；Duolingo 将主课程路径与错题/专项练习分开。见 [ChatGPT Projects](https://help.openai.com/en/articles/10169521-chatgpt-projects) 与 [Duolingo Practice Hub](https://blog.duolingo.com/guide-to-duolingo-practice-hub/)。

## 2. 目标信息架构和关键体验规格

### 2.1 导航

一级导航固定为：`今日`、`练习`、`资料`、`进展`、`设置`。

- `今日`：唯一主 CTA 是当前推荐动作；最多展示 3 个备选，不做仪表盘卡片墙。
- `练习`：测验、错题复习、间隔复习、Feynman；每项展示“为什么是现在”。
- `资料`：工作区来源、生成笔记、搜索与删除/恢复。
- `进展`：目标、计划版本、证据时间线、待验证洞察、周报。
- `设置`：模型、隐私、导入导出和高级运行记录。Agent Studio 从默认导航移入这里的“运行记录”。

左侧栏只在 desktop 常驻；tablet/mobile 为带焦点锁定的抽屉。右侧栏不再常驻：它改为当前动作的 Context Sheet，默认折叠，任务/干预变更后自动失效刷新。

### 2.2 首次使用（少于 3 分钟）

1. 说明“Cortex 根据你的练习证据安排下一步”，并给出本地/私有数据说明。
2. 验证 LLM provider；失败时提供模板模式，不能静默进入空产品。
3. 用户填写目标、期限、每周可用时段和自评；生成计划**草案**，展示工作量、风险与调整入口。
4. 用户确认草案后创建第一个 `today action`；立即进入对应练习，而不是跳 Settings 或 Agent Studio。
5. 完成首项动作后展示证据、影响和下一次建议。

### 2.3 今日、任务与干预

`TodayAction` 是 UI projection，不是另一个可随意编辑的表。它由最高优先级未完成 Task、到期 Review 或已批准 Intervention 计算得出，包含：动作名称、预计时长、原因、证据来源、开始/稍后/跳过。

- `开始` 按 `task_type` 深链到 Quiz、Revision 或 Feynman，并传递 `task_id`。
- `稍后` 需要选择建议时间或自定义时间，写入 reason；可 Undo。
- `跳过` 需要原因并触发轻量调整，不可默默标记完成。
- 完成动作只在确有状态迁移时发一次 `task.completed` 事件。
- 干预卡包含证据、建议、预期收益、成本、批准/拒绝；批准后显示所建任务并可进入。

### 2.4 测验、复习和洞察

- 测验先创建 `AssessmentSession`，客户端只得到 `QuestionView`（id、stem、options、time limit），永不含答案、解析、判分提示。
- 提交答案后由服务端评分，返回 `AttemptResult`；会话结束才显示主题总结、错因、下一动作。
- 错题与间隔复习是二级入口，可按 topic、到期、错误类型筛选；每张卡只有一个开始动作。
- Feynman 的模型降级结果标记为 `evaluation_status=unavailable`，不进入掌握度/盲区计算。
- 洞察最少显示样本数、时间窗口、置信级别、反例数量、下一项验证任务；单次低分只能显示“信号”，不得显示“稳定盲区”。

### 2.5 对话与资料

- 点击“新对话”后才创建 conversation；打开 Chat 页面不产生空记录。
- 输入支持 Shift+Enter；流取消向服务端发送 `cancel_generation`，UI 仅展示已确认持久化的内容。
- 附件默认不自动复用。每条消息明确选择“本次引用的资料”，显示数量、估算上下文、解析状态和移除入口。
- 资料条目有 source、摘要、所有关联对话、引用、原文件操作、删除/恢复状态；删除行为明确区分“从当前对话移除”和“从工作区彻底删除”。
- 全局搜索必须搜索资料/笔记/对话标题与内容；若尚未实现，快捷键文案只能叫“快速导航”。

### 2.6 移动与无障碍验收规格

目标视口：360、390、768、1024、1440 px；每个关键流覆盖 portrait，360/390 覆盖单手操作。

- 最小触控目标 44×44 px；正文基础字号 16px；不依赖 hover 才能看见操作。
- 抽屉和 Dialog 使用 Radix，具备 aria label、focus trap、Escape 关闭、焦点返回。
- 支持 keyboard-only：Tab、Shift+Tab、Enter、Space、Esc、上下键搜索结果。
- `prefers-reduced-motion` 下禁用非必要动画；色彩不是唯一状态载体。
- 断网、空数据、加载、权限不足、作业失败均有可恢复状态和明确 CTA。

## 3. 技术目标架构

### 3.1 运行时：Evidence-driven Capability Runtime

```mermaid
flowchart LR
  U["用户 Command"] --> G["Actor / 校验 / 幂等"]
  G --> LR["LearningRuntime"]
  LR --> TX["Aggregate + Event + Outbox（同一事务）"]
  TX --> P["Read Projections"]
  TX --> POL["Policy Engine"]
  POL --> IP["InterventionProposal"]
  IP --> UC["用户确认 Command"]
  UC --> CI["CapabilityInvocation"]
  CI --> W["Durable Worker"]
  W --> CR["CapabilityResult + Evidence"]
  CR --> TX
  P --> UI["Today / Practice / Progress"]
```

职责边界：

- `LearningRuntime` 是深模块，对外只暴露 `record_evidence`、`decide_intervention`、`get_state`。内部隐藏事件、投影、策略和 outbox。
- `AssessmentSession` 隐藏题目答案、提交幂等、评分和适应调度。
- `ContentIngestion` 隐藏文件校验、对象名、解析、切块、索引、重试与垃圾回收。
- `JobRuntime` 隐藏队列、租约、worker、取消、重试、SSE 回放；禁止业务层保存 `asyncio.Task`。
- `Capability` 是受约束 adapter：`execute(CapabilityRequest, CapabilityContext) -> CapabilityResult`，声明 JSON schema、工具白名单、超时、最大 token/成本、可否产生副作用和证据来源。

这不是全局 Supervisor。Policy 只生成建议；Capability 只执行已经授权的命令；LLM 输出是候选内容，必须经 schema 与确定性 domain command 才能改变状态。

### 3.2 数据模型与迁移

路线 A 继续单 workspace，但每个表预留 `workspace_id` 的迁移策略；不要现在创建没有授权语义的假多租户表。路线 B 开启前执行下表：

| 聚合 | 新/调整字段 | 约束 |
| --- | --- | --- |
| `Workspace` / `Membership`（路线 B） | id、name、created_at；user_id、role | unique membership；所有业务查询按 workspace scope |
| `AssessmentSession` | id、workspace_id、topic、status、started_at、finished_at、idempotency_key | status enum；唯一 `(workspace_id,idempotency_key)` |
| `QuestionPresentation` | session_id、question_id、ordinal、presented_at | 唯一 `(session_id,question_id)`；不复制 answer 到 view |
| `LearningEvent` | workspace_id、event_type、aggregate_type/id、payload、causation_id、correlation_id、idempotency_key | unique `(workspace_id,idempotency_key)`；payload schema version |
| `OutboxMessage` | event_id、kind、payload、status、attempts、available_at、locked_until | unique event/kind；worker 可重试 |
| `InterventionProposal` | workspace_id、evidence_snapshot、decision_reason、decided_at、result_task_id | draft/approved/rejected/expired enum |
| `CapabilityInvocation` | workspace_id、capability_name、request、status、budget、attempt、job_id | 有限状态机与 correlation id |
| `StoredObject` | workspace_id、object_key、sha256、mime、size、scan_status、deleted_at | UUID object_key、content hash、软删除/GC |

采用 Alembic：`backend/alembic/versions/` 是唯一 schema 演进来源；删除 `Base.metadata.create_all` 的生产建表职责和 `core/migrations.py` 的手写 ALTER。保留一次性升级脚本，将现有 SQLite 数据备份、演练迁移、校验行数与哈希后切换。

### 3.3 API 契约

统一响应错误：`{ "error": { "code", "message", "request_id", "details" } }`；所有写请求支持 `Idempotency-Key`。

| API | 行为 |
| --- | --- |
| `POST /api/assessment-sessions` | 创建或幂等返回 session，响应不含答案 |
| `GET /api/assessment-sessions/{id}/next-question` | 返回一个 `QuestionView`，无答案/解析 |
| `POST /api/assessment-sessions/{id}/attempts` | 提交一次答案，返回 AttemptResult；重复 key 原样返回 |
| `POST /api/interventions/{id}/decision` | approved/rejected，approved 原子创建 Task/ReviewSchedule 与 event |
| `POST /api/jobs` | 创建持久 job，返回 job id；不直接 `asyncio.create_task` |
| `POST /api/jobs/{id}/cancel` | 请求取消，worker 在可中断边界确认；返回状态 |
| `GET /api/jobs/{id}/events?cursor=` | 基于持久 event id 的 cursor/SSE 回放 |
| `POST /api/materials/ingestions` | 创建上传/解析 job，返回 `ingestion_id` 和状态 URL |
| `DELETE /api/materials/{id}` | 软删除并排队清理 raw object/vector；返回可恢复期限 |

### 3.4 安全与部署

1. 私有部署用 Cloudflare Access、Authentik 或 oauth2-proxy 之一作为 OIDC gateway；Nginx 仅监听 loopback 或可信 reverse proxy network。
2. production 禁 FastAPI docs/openapi；加入 TrustedHost、明确 CORS origins、request ID、严格 body limit、rate limit、CSP、Permissions-Policy、HTTPS 后 HSTS。
3. provider key 放 deployment secret 或用主密钥加密的 secret store；日志、导出、异常绝不输出 key。
4. provider custom URL 仅允许 `https`、域名 allowlist 或有出站 proxy 的 verified host；解析后拒绝 loopback/link-local/private/metadata IP，连接时再次校验。
5. 上传采用 UUID key、magic bytes/MIME、10MB 之外另加 PDF 页数、解压比、文本长度限制；解析与 embedding 在 worker，不在 async HTTP request 内执行。
6. 生产以 Postgres + 对象存储 + 队列为目标；SQLite/Chroma 仅允许单机私有 Beta，并在 config 中启动时强校验单实例。

## 4. 分阶段实施计划

### Milestone 0：发布边界与工程脚手架（2–3 天，串行）

**目标：** 消除“本地应用被误当公网服务”的状态，并建立可测试的基础设施入口。

**文件与任务：**

1. 修改 `docs/adr/001-release-boundary.md`：记录路线 A、威胁模型、数据类型、保留期、网关选型、路线 B 触发条件。
2. 修改 `.env.example`、`backend/core/config.py`：增加 `CORTEX_DEPLOYMENT_MODE=desktop|private_web|multi_tenant`、`TRUSTED_HOSTS`、`EXTERNAL_BASE_URL`；production 缺少 gateway identity config 时拒绝启动。
3. 修改 `docker-compose.yml`、`deploy/nginx/default.conf`：仅 bind `127.0.0.1:8080:80`；加 web healthcheck、restart policy、read-only rootfs（为 data/tmp 显式挂载）、资源限制与 TLS/upstream 部署说明。
4. 新增 `backend/core/http_security.py`、修改 `backend/main.py`：request ID、Trusted Host、production docs 禁用、安全头、结构化 access log。
5. 新增 `backend/tests/test_production_config.py`、`backend/tests/test_security_headers.py`：不完整生产配置启动失败；健康响应有 request id/security headers；docs 在 production 404。

**验收：** `docker compose config` 通过；裸公网端口不存在；生产配置缺 gateway 时失败；本地 5175/8087 开发模式不受影响。

### Milestone 1：可信测验与学习闭环（5–7 天，核心垂直切片）

**目标：** 一次低分能可靠导向并完成补救动作，且无法提前读取答案。

**后端任务：**

1. 新增 `backend/models/assessment.py`、`backend/schemas/assessment.py`、`backend/routers/assessment.py`；新增 migration。定义 `AssessmentSession`、`QuestionPresentation`、`Attempt`、`QuestionView`、`AttemptResult`。
2. 修改 `backend/services/quiz_generator.py`：生成只持久化 `QuizQuestion`，不把答案交给序列化层；为题目 JSON 增加 Pydantic validation 与 malformed fallback 标签。
3. 修改 `backend/routers/quiz.py`：弃用/迁移 `POST /generate` 返回答案的契约；旧端点仅在开发 profile 返回 410 与迁移说明，前端改用 session API。
4. 新增 `backend/services/learning/runtime.py`、`backend/services/learning/outbox.py`、`backend/models/outbox.py`；`record_evidence`、`decide_intervention` 在单一 DB transaction 内写 aggregate/event/outbox。
5. 修改 `backend/routers/learning.py`、`backend/services/adaptive.py`：审批产生 `intervention.confirmed` 和明确 Task/ReviewSchedule；所有不可信模型降级不更新 mastery。
6. 新增 `backend/tests/test_assessment_session.py`、`test_intervention_closure.py`、`test_idempotency.py`：断言 JSON 永无 answer；重复提交不新增 Attempt/Task；批准后任务可查询且完成回写 evidence。

**前端任务：**

1. 新增 `frontend/src/features/assessment/types.ts`、`api.ts`、`AssessmentSessionPage.tsx`；修改 `frontend/src/pages/Quiz.tsx` 与 `frontend/src/api.ts`。
2. 新增 `frontend/src/features/today/TodayActionCard.tsx`；修改 `Dashboard.tsx`、`Tasks.tsx`，使 start/skip/postpone/undo 与 task route 参数一致。
3. 新增 Vitest + React Testing Library 配置、`Quiz.test.tsx`、`TodayActionCard.test.tsx`；新增 Playwright `e2e/learning-loop.spec.ts`。

**验收：** 浏览器网络请求、DOM 和 API 均找不到答案；从低分到批准干预再到完成任务的事件按 correlation id 可回放；刷新与双击不重复创建任务。

### Milestone 2：持久 Job 与 Capability Runtime（5–7 天，串行基础后可并行适配）

**目标：** 将当前进程内 Agent 改为可恢复的受约束能力执行系统。

**任务：**

1. 新增 `backend/models/job.py`、`backend/schemas/job.py`、`backend/services/jobs/runtime.py`、migration；定义 Job/JobEvent/CapabilityInvocation 有限状态机。
2. 新增 `backend/worker.py`、`backend/services/jobs/consumer.py`；worker 从 Outbox 拉取、租约锁定、指数退避、记录 event。修改 Docker 增加 `worker` 服务。
3. 修改 `backend/services/agent/runner.py`、`backend/routers/agent.py`：移除 `ACTIVE_RUNS` 和 request 内 background task；改为 enqueue/cancel/resume/event cursor。
4. 新增 `backend/services/capabilities/base.py`、`registry.py`、`contracts.py`；将 `services/agent/workers/*` 包装成 capability adapters。保留 LangGraph 仅作为个别 capability 内部实现，取消全局 supervisor/固定 `INTENT_PLAN` 作为业务控制面。
5. 修改 `backend/services/llm/client.py`：请求级 timeout、concurrency/cost budget、可持久的 provider health，失败写结构化状态，不将降级成功伪装为证据。
6. 新增 `backend/tests/test_job_recovery.py`、`test_job_idempotency.py`、`test_capability_budget.py`；故障注入 worker restart、超时、重复 outbox delivery。
7. 修改 `frontend/src/pages/AgentStudio.tsx`：改名“自动化运行记录”，展示输入摘要、预算、状态、证据、取消/重试；从主导航移除。

**验收：** worker 被杀后 running job 可恢复；SSE 重连按 cursor 无重复；同一 command 重投不产生第二次副作用；LLM 消耗超预算时进入明确失败/待确认状态。

### Milestone 3：工作区、资料与聊天可信上下文（4–6 天，可与 Milestone 2 后半并行）

**目标：** 用户能知道什么资料正被使用，并能完整管理其生命周期。

**任务：**

1. 新增 `backend/models/stored_object.py`、`backend/services/ingestion/service.py`、`parser.py`、`reconciler.py`；修改 `uploaded_materials.py` 为兼容 adapter，之后删除旧同步路径。
2. 新增 object key、MIME/magic、hash、scan/parse/index status、soft delete；索引由 Outbox consumer 执行并有 retry/reconcile command。
3. 修改 `backend/routers/materials.py`、`conversations.py`：新增 ingestion status、material detail、delete/restore、cursor pagination；每条 chat message 仅传显式 `attachment_ids`。
4. 新增 `frontend/src/features/materials/MaterialDetailDrawer.tsx`、`IngestionStatus.tsx`；修改 `Materials.tsx`、`ChatBox.tsx`：逐条消息选择引用、上传进度、来源预览、原文件下载、删除说明。
5. 新增 `backend/tests/test_ingestion_security.py`、`test_material_deletion.py`、`frontend/src/features/materials/*.test.tsx`、`e2e/material-lifecycle.spec.ts`。

**验收：** 同名并发上传不覆盖；非法/超页 PDF 被拒绝；删除后 raw file、DB record、vector 都可审计；对话附件不再隐式污染后续所有问题。

### Milestone 4：商业化产品工作台与移动端（5–7 天，可和 M3 前端部分并行）

**目标：** 从工具集合变为可完成的个人学习工作流。

**任务：**

1. 新增 `frontend/src/features/onboarding/`、`workspace/`、`practice/`、`progress/`；修改 `App.tsx`、`AppShell.tsx`，实现 onboarding route guard、五项信息架构、404/error boundary。
2. 修改 `Roadmap.tsx`：目标 CRUD/activate/archive、计划版本与确认记录、生成原因；消除静默 `catch` 和主要内联布局。
3. 修改 `Revision.tsx`、`Feynman.tsx`、`Insights.tsx`：显示 evidence、sample size、confidence、next verification；feynman fallback 显示不可评估。
4. 修改 `SearchPalette` 实现全文搜索；若 MVP 先只做导航，变更文案/快捷键，补 arrow/enter/focus trap。
5. 拆分 `frontend/src/App.css` 为 `styles/tokens.css`、`layout.css` 与 feature CSS modules；统一 360/390/768/1024/1440 断点和 16px 基础字体。
6. 用 Radix 替换手写 dialogs/drawers；修改 `ChatBox.tsx` 不自动建空会话，支持 Shift+Enter、服务端取消、会话搜索/归档。
7. 新增 `e2e/onboarding.spec.ts`、`today-action.spec.ts`、`mobile.spec.ts`、`a11y.spec.ts`；每条主链录制截图作为 visual baseline。

**验收：** 新用户 3 分钟完成首项练习；360px 无横向滚动、无不可点击按钮；仅键盘能完成 onboarding、答题、批准干预和删除资料；所有页面有 loading/empty/error/permission 状态。

### Milestone 5：生产质量、运维与发布（4–5 天，最后串行）

**目标：** 让私有 Web Beta 可观测、可恢复、可安全迭代。

**任务：**

1. 新增 `.github/workflows/ci.yml`（或实际 CI 平台对应配置）：后端 Ruff/Pyright/pytest，前端 lint/type/build/Vitest，Playwright/axe，OpenAPI contract，migration smoke，Compose startup，dependency/SBOM/container scan。
2. 新增 `backend/core/observability.py`：JSON logs、request/job/event correlation、metrics、trace；在 LLM/worker/export/ingestion 记录延迟、错误和成本，不记录敏感正文与 key。
3. 修改 `backend/routers/export.py`、`services/exporter.py`：preview 生成临时 diff，确认后才写 Vault；备份加密/保留期/manifest/restore verifier，中文 PDF 容器字体测试。
4. 新增 `scripts/backup-verify.ps1`、`scripts/release-smoke.ps1`、`docs/runbooks/{backup-restore,incident,rollback}.md`。
5. 在 staging 执行迁移、worker kill、备份恢复、LLM timeout、10 个并发 SSE、上传异常和回滚演练。

**验收：** 任何发布能一键跑完整质量门；一次备份可恢复到隔离环境并通过 manifest；runbook 能让未参与开发的人定位 Job/导出/上传失败。

## 5. 依赖、并行与里程碑门禁

```mermaid
flowchart LR
  M0["M0 发布边界"] --> M1["M1 可信学习闭环"]
  M1 --> M2["M2 持久 Job/Capability"]
  M1 --> M3["M3 资料与聊天"]
  M1 --> M4["M4 产品与移动端"]
  M2 --> M5["M5 上线工程"]
  M3 --> M5
  M4 --> M5
```

| 阶段 | 可并行项 | 不可并行原因 |
| --- | --- | --- |
| M0 | ADR 与 CI skeleton | 部署模式、网络入口和配置必须先定 |
| M1 | 后端 session/model 与前端页面可在 API schema 确认后并行 | event/idempotency 数据契约必须先落定 |
| M2/M3/M4 | M2 后端、M3 UI、M4 UI 可由不同人并行 | 共享 `api.ts` 和 migration 必须单 owner 合并 |
| M5 | CI、runbook、observability 可并行 | 必须等待上游契约稳定后做最终 gate |

每个 Milestone 结束执行：`backend pytest`、`frontend build`、对应 Vitest/Playwright、migration upgrade、`docker compose config`。没有全部通过，不开始下一阶段。

## 6. 测试矩阵与发布门禁

| 风险 | 自动验证 | 人工验证 |
| --- | --- | --- |
| 答案泄露 | API contract test 断言递归 JSON 无 `answer/explanation` | DevTools 检查首题请求 |
| 事件闭环 | 低分→proposal→approve→task→complete 集成测试 | 进展时间线可解释每个变化 |
| 幂等/恢复 | duplicate key、worker crash、outbox redelivery 测试 | 重启 compose 后重新连接 SSE |
| 越权/密钥/SSRF | auth matrix、private IP URL、安全快照扫描 | gateway 未登录/过期会话访问 |
| 上传/删除 | magic/PDF bomb/同名/删除对账测试 | 用户可理解删除影响和恢复期限 |
| 交互与移动 | Playwright + axe + 5 个视口 screenshot | 真机 iOS Safari/Android Chrome smoke |
| 性能 | k6/Locust：SSE、上传、检索、LLM timeout | 观察 dashboard 在慢网下的 loading/cancel |
| 恢复 | backup restore 和 migration forward test | 按 runbook 演练回滚 |

发布 Go/No-Go：所有 P0/P1 automated checks 通过；无 critical/high SAST 或依赖漏洞；备份恢复成功；真实移动浏览器完成首日流程；安全负责人/产品负责人各签一次 checklist。任何一项缺失即 No-Go。

## 7. 路线 B：公开多租户的追加项目（12–16 周，不能与 Beta 混入）

在路线 A 的指标稳定至少两个周期后才开始。新增工作：

1. OIDC login、User/Workspace/Membership、邀请与角色（owner/member/viewer）。
2. 每张领域表和所有 vector/object key 带 workspace scope；所有 repository endpoint 强制 actor scope；新增 BOLA/IDOR 测试。
3. Postgres + Redis/queue + object storage；tenant quota、LLM budget、账单/用量和 abuse controls。
4. sharing/export/audit/data retention/DSAR 的产品和法律设计。
5. 分批迁移、回滚、可观测性和 support tooling。

这是新产品边界，而不是 “在 Settings 里加注册登录” 的小改动。

## 8. 实施前检查清单

- [ ] 用户确认路线 A 是本轮唯一发布目标。
- [ ] 在独立分支实施；不把 `.runtime-logs/`、`tsconfig.app.tsbuildinfo` 等现有无关改动纳入提交。
- [ ] 创建 staging 数据目录与匿名化 seed/reset 脚本，不污染本地真实学习数据。
- [ ] 每个 migration 先备份、在副本演练 upgrade、记录 rollback 边界。
- [ ] 每个 API 契约变更先写 contract test，再改后端和前端。
- [ ] 每个完整 Milestone 才合并；不以“页面能打开”作为验收。
