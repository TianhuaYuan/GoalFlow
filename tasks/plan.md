# Cortex 上线审查与改造计划

> 审查日期：2026-08-10。范围为当前 `main` 应用、Docker/Nginx、前端源码及正在监听的开发服务（5175/8087）。本文件不代表已实施。

## 发布判定

- **本地单用户演示**：可用，但存在学习闭环和误操作体验缺口。
- **私有 Web Beta**：暂不可发布；先完成 P0，并放在身份认证网关之后。
- **公开/多租户 Web**：当前不可发布；需要先完成“身份模型 + 全数据归属 + 授权”的基础重构，不能仅把 Docker 端口暴露到公网。

当前代码把自己定义为“本地单用户、无认证”（`backend/main.py`），但 Compose 将 Nginx 暴露为 `8080:80`。`CORTEX_APP_ENV=web_private` 是配置标签，不是访问控制。

## 第一性原理：产品应该完成什么闭环

用户购买的不是一组 AI 页面，而是可验证的学习进展：

```mermaid
flowchart LR
  A["目标与可用时间"] --> B["今天可执行的一步"]
  B --> C["作答 / 复述 / 练习"]
  C --> D["可信证据"]
  D --> E["掌握度与原因"]
  E --> F["可解释的干预建议"]
  F --> G["用户确认或拒绝"]
  G --> H["任务 / 复习真正被安排"]
  H --> C
```

现状在 `G → H` 断裂：批准干预只改 `InterventionProposal.status`，不会创建任务、安排复习或记录确认事件。测验生成还把答案提前返回，`C → D` 的证据不可信。因此不能用“多 Agent 页面数量”衡量产品成熟度。

## P0：阻断 Web 发布的问题

| 问题 | 可验证证据 | 必须改成什么 | 验收 |
| --- | --- | --- | --- |
| 无身份、无授权、无数据隔离 | `backend/main.py` 明示无认证；所有路由直接读写全局 SQLite；`/api/export/backup` 可导出全部数据 | 发布模式二选一：私有单用户部署采用 OIDC/Access 网关并限制网络入口；公开产品引入 `User/Workspace/Membership`、`CurrentActor` 和所有聚合的 workspace FK/RLS 查询边界 | 未登录不可访问 API/UI；A 无法读写、导出或猜测 B 的任何资源 |
| LLM 密钥和 SSRF 风险 | `LLMProvider.api_key` 明文存储；任意 `base_url` 可被创建并由 `/providers/{id}/test` 主动请求 | 密钥进 secret manager/加密信封；公开模式禁止任意 URL，或完成 scheme、DNS 重解析、私网/IP 段拒绝、出站代理和审计 | 数据库/备份无明文 key；`localhost`、RFC1918、metadata 地址均被拒绝 |
| 测验答案泄露 | `backend/routers/quiz.py:66` 生成接口返回 `include_answer=True` | 建立 `AssessmentSession`；题目视图永不含答案，答案只在服务端评分并在提交后按权限返回 | 生成/拉题响应和前端网络面板均无标准答案；重复提交幂等 |
| 学习干预是假闭环 | `backend/routers/learning.py:116-126` 仅更新 status | 审批命令在同一事务写入 `intervention.confirmed`、幂等键和真正的 `Task/ReviewSchedule`；拒绝写原因；投影可回溯 | 批准后任务立即可见、可执行、完成后反哺同一建议；重复点击不重复建任务 |
| Agent 任务不耐故障 | `ACTIVE_RUNS: dict[int, asyncio.Task]` 是进程内状态；重启只标记 `recoverable` | 用持久化 Job + outbox + 独立 worker/队列；状态机 `queued/running/awaiting_approval/succeeded/failed/cancelled`；SSE 从事件表回放 | worker 重启、浏览器断连、重复投递均不丢任务或重复副作用；可取消/重试/恢复 |
| 上传与知识库不可安全运营 | 扩展名判断、同步全量读写/PDF 解析；秒级文件名冲突；先落盘再判重；向量库与 DB 不原子 | `ContentIngestion` 深模块：UUID 对象键、魔数/MIME、页数/解压/CPU 限制、异步解析，文件元数据、删除/保留期和索引对账任务 | 同名并发不覆盖；恶意/超限文件失败可解释；删除后原文、向量和元数据均可证明清除 |
| 公开入口缺发布防线 | Nginx 仅 3 个安全头；无 TLS/认证/限流/healthcheck/restart/资源限制 | 网关处理 TLS、OIDC、rate limit、request size；补 CSP、HSTS（HTTPS 后）、Permissions-Policy、Trusted Host、生产禁 docs；容器健康、优雅退出和资源配置 | 外部安全扫描、鉴权回归、Compose 重启与故障注入通过 |

## 目标架构：Evidence-driven Capability Runtime

不继续把 LangGraph Supervisor–Worker 换名字。该模式仍是 `INTENT_PLAN → 静态 workers → aggregate`，源码注释也承认其来自 cr-agent。改为“命令、证据、策略、能力”分层：Agent 是受约束的能力执行器，不是产品主角；LLM 不能直接写业务状态。

```mermaid
flowchart LR
  UI["UI / API Command"] --> Auth["Actor + 授权 + 幂等"]
  Auth --> Domain["Learning Runtime 深模块"]
  Domain --> Ledger["事务：Aggregate + Event + Outbox"]
  Ledger --> Projector["投影：掌握度 / 待办 / 洞察"]
  Ledger --> Policy["Policy：基于证据提出 Proposal"]
  Policy --> Approval["用户确认命令"]
  Approval --> Capability["Capability Invocation"]
  Capability --> Result["结构化 Result + 成本/证据"]
  Result --> Ledger
  Outbox["Outbox"] --> Worker["可恢复 Worker / Queue"]
```

### 四个深模块及小接口

1. `LearningRuntime`: `record_evidence`, `decide_intervention`, `get_learner_state`。内部隐藏事件、投影、策略、幂等和 outbox。
2. `AssessmentSession`: `create_session`, `present_question`, `submit_answer`, `finish_session`。内部隐藏题库、答案、评分、适应策略和重试。
3. `ContentIngestion`: `start_ingestion`, `get_status`, `delete_material`。内部隐藏原件、解析、切块、索引、失败补偿。
4. `JobRuntime`: `enqueue`, `cancel`, `resume`, `stream_events`。内部隐藏租约、队列、重试、事件回放。

能力统一为 `Capability.execute(request, context) -> CapabilityResult`，并为每项能力声明输入/输出 schema、允许工具、超时、成本上限、证据来源和副作用类型。现有 researcher/planner/mri 等 worker 先作为 adapter 接入；只有确实独立的能力才允许并发 fan-out。这样与 cr-agent 的差异落在持久化决策与证据治理，而不只是编排图的形状。

## P1：进入封闭 Beta 前完成

### 1. 数据与后端边界

- 用 Alembic 或等价的、版本化且可锁定/测试的迁移替换 `create_all + 手写 ALTER TABLE` 的双重 schema 所有权。
- 所有状态字段改为 enum/check constraint；`TaskUpdate` 区分“未更新”和“清空日期”；依赖关系变为 FK/关联表，不存 CSV。
- 列表接口使用 cursor pagination、最大 page size；聊天消息、Agent 事件、证据、错题均按范围分页。
- 事务内只写领域数据和 outbox；异步索引、通知、Agent 启动由 worker 消费。补偿与 reconciliation 必须可观测。
- 为所有外部输入定义 Pydantic schema、长度/数量上限和错误码；LLM 输出使用严格 JSON schema 和降级标记，不能把 fallback 0.5 当真实学习证据。

### 2. 真正可用的学习体验

- 首次使用独立为 onboarding flow：选部署/隐私模式 → 配置模型 → 设置目标与时间 → 生成可编辑草案 → 展示首个可执行动作。失败、排队、未配置模型均有明确状态。
- 目标提供创建、编辑、激活、归档和删除；计划应有版本、生成理由、差异与确认记录。
- 任务提供 start/continue/skip/postpone（含原因、建议日期、undo）；按任务类型直接进入 Quiz、Revision、Feynman，而非只改状态。
- 洞察必须区分“单次信号 / 待验证 / 稳定模式”，设最小样本、时间窗口、置信度、反证；页面文案与算法一致。
- Quick Capture、资料、对话附件都要有详情、搜索、来源、引用、删除/恢复/保留策略。删除对话时明确附件是否保留为资料。

### 3. 前端交互、移动端和可访问性

- 用 TanStack Query（或等价缓存层）统一 server state、失效刷新、loading/error/offline/retry；去掉 `catch(() => {})` 的静默失败。
- API client 加超时、Abort、typed error、请求 ID、必要写操作的 idempotency key；由 OpenAPI 生成类型或在边界做 schema 校验。
- 搜索面板要么改名为“导航”，要么实现资料/笔记/对话全文搜索；修正 `/` 与 `⌘K` 提示，并补键盘上下/回车/焦点管理。
- 聊天不自动创建空会话；支持 Shift+Enter、多会话搜索/归档/删除、附件逐消息选择、大小/解析/隐私提示和取消语义。浏览器取消应通知服务端停止 job，而不只是终止读取 SSE。
- 响应式布局采用统一断点（phone/tablet/desktop），对两侧栏设计抽屉、焦点锁定、返回焦点与 44px 触控目标；正文默认提升至约 16px。不要只把三栏强行压成单列。
- `App.css`（2152 行）拆为 token、layout、feature-scoped styles；去掉 Roadmap 等页面的内联布局样式，保留视觉 token。复用已安装的 Radix Dialog/Popover，而不是手写半可访问对话框。
- 增加 404、路由级 error boundary、空态、骨架、成功反馈、危险操作二次确认和可撤销反馈。右侧洞察面板在任务/干预完成后必须失效刷新。

### 4. 可运营性与质量门禁

- 结构化日志（request/job/event correlation ID）、metrics、trace、LLM 成本/延迟/失败率、队列深度和审计日志；为敏感导出、密钥操作、删除建立不可抵赖记录。
- CI：`uv sync --frozen`、Ruff、Pyright/Mypy、后端 unit/integration、frontend lint/type/build、Vitest、Playwright、axe、OpenAPI contract、迁移 smoke、Compose startup、SAST/依赖/SBOM/镜像扫描。
- 备份必须有加密、保留期、恢复演练和校验；导出预览不得先写真实 Obsidian Vault。中文 PDF 需在容器内安装并验证 CJK 字体。

## 实施顺序（按垂直切片）

### Slice 0：先确定发布边界（0.5 天）

默认路线：**私有单用户 Web Beta**，接入 OIDC/Access 网关，不公开裸 API。若要公开产品，在此处切换到多租户路线，后续所有 slice 均加入 `workspace_id`。

验收：一页 ADR 记录身份模式、数据归属、成本承担方、数据保留期、目标用户和不支持事项。

### Slice 1：可信测验与任务闭环（3–5 天）

1. 新建 AssessmentSession/QuestionPresentation/Attempt 迁移与 API。
2. 改 Quiz UI：答题前无答案、结束页展示结果和下一动作。
3. 实现 `decide_intervention` 命令：批准创建 task/review，事件、outbox、投影同事务。
4. 任务页 deep-link 到执行工具，并在完成后回写 evidence。
5. 写 API、集成、前端和 Playwright 用例。

验收：从“测验低分”到“批准建议”到“完成补救任务”能一条链回放，任意刷新/重试不重复。

### Slice 2：身份、机密与上传防线（4–7 天）

1. 私有模式先接网关与网络策略；多租户模式先做 actor/workspace/migration/repository scope。
2. 加 auth middleware、授权策略、速率限制、请求限制、安全头和生产禁 docs。
3. 将 provider secret 移出业务表或加密，落实 SSRF 保护。
4. 重建上传/索引生命周期与删除对账。

验收：访问控制、跨主体越权、恶意上传、内部地址 SSRF、密钥备份泄露的自动化测试通过。

### Slice 3：持久能力运行时（4–6 天）

1. 引入 `JobRuntime`、outbox consumer、worker 容器和事件 schema。
2. 以 capability adapter 包装现有 workers；去除对 `ACTIVE_RUNS`、固定 `INTENT_PLAN` 和全局 supervisor 的业务依赖。
3. 实现取消、重试、恢复、预算、结果证据和审计。
4. Agent Studio 降级为受控的“自动化运行记录”，普通用户入口改为目标/任务结果。

验收：进程重启、重复消息、长任务、拒绝审批和 SSE 重连均可验证；每次能力调用有输入、结果、成本、证据和责任主体。

### Slice 4：产品工作台与移动体验（4–6 天）

1. 做独立 onboarding、目标管理、计划版本和任务 action router。
2. 统一数据获取与错误状态；修复搜索、聊天、资料、导出和洞察的假闭环。
3. 用真实 360/390/768/1024/1440 宽度跑浏览器验收、键盘验收和 screen reader spot-check。
4. 补真实种子数据与 reset 脚本，只在开发 profile 可用。

验收：新用户可在 3 分钟内完成首轮学习；移动单手操作无横向溢出、无遮挡、无无法关闭抽屉；核心流 keyboard-only 可完成。

### Slice 5：上线工程化（3–5 天）

1. 迁移、备份/恢复、监控、告警和 runbook。
2. CI/CD、镜像安全、环境配置校验和预发布环境。
3. 性能测试：并发 SSE、上传/解析、向量检索、LLM 超时/故障注入。
4. 发布演练与回滚方案。

验收：满足定义的 SLO，能在演练中恢复备份、回滚版本、定位一次失败任务，且不丢证据或重复副作用。

## 角色对抗性审查摘要

| 角色 | 会否接受当前产品 | 核心阻断 |
| --- | --- | --- |
| 学习者 | 否，工具很多但下一步与进展证据不稳定 | 任务不直达行动；洞察单样本却显示长期判断；资料/对话/笔记的查找与删除不闭环 |
| 面试官 | 否，容易追问到架构真实性 | Agent 图仍是 cr-agent 风格的静态 worker 编排；无持久队列、授权、测试/CI、真实多用户边界 |
| 后端工程师 | 否 | 全局数据、手写迁移、多处 commit、异步路由内同步 I/O、缺乏幂等与事务边界 |
| 前端/UX 工程师 | 否 | 无前端测试；静默失败；三栏/抽屉的移动与键盘语义不完整；搜索与最近访问存在假承诺 |
| 安全/SRE | 否 | 裸露 Web、明文密钥、任意出站 LLM URL、全量备份、无速率/审计/告警/恢复演练 |
| 产品负责人 | 否 | 没有清晰的单一成功指标；用户价值被 Agent Studio 分散；审批/导出/预览的承诺与真实副作用不一致 |

## 验证现状与限制

- 已确认开发服务监听在 `127.0.0.1:5175` 与 `127.0.0.1:8087`，健康接口返回 HTTP 200。
- 前端生产依赖 `npm audit --omit=dev` 结果为 0 个已知漏洞；这不能替代后端依赖、镜像和运行态扫描。
- 前端只有 dev/build/preview scripts，未发现 frontend test script/测试文件，也未发现 CI 目录。
- 尝试连接内置浏览器对 `http://127.0.0.1:5175` 做截图和交互实测，但浏览器运行内核初始化报“failed to write kernel assets（路径不存在）”。因此本次 UI 结论来自运行端口、HTTP 与源码审查；Slice 4 将真实浏览器/设备验收设为必过门禁。
