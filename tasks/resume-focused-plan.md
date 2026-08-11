# Cortex 秋招版后续任务计划

> 目标：把 Cortex 从“另一个 Supervisor-Worker 多 Agent 应用”收敛为“面向求职者的自适应面试教练”，用一条可演示、可评测、可解释的长期学习闭环，与 `ai-resume-analyzer`、`cr-agent` 形成明确能力分工。
>
> 执行原则：先完成垂直闭环，再补可靠运行时，最后做薄产品面。暂不追求公开 SaaS、多租户、全页面商业化和大规模基础设施。

## 0. 架构决策：必须换边界，不换技术栈

### 保留

- FastAPI、SQLAlchemy、现有学习事件/证据/干预模型。
- BKT/FSRS 与现有状态估计能力。
- LangGraph 作为高延迟能力的执行适配器。
- 现有 `researcher/planner/mastery_judge/meta_coach` 等 Worker，但全部降级为 `Capability` 实现。

### 移除主叙事

- `INTENT_PLAN -> static workers -> aggregate` 作为产品主流程。
- 全局 Supervisor 直接决定业务状态。
- Agent Studio 作为普通用户的第一入口。
- LLM 直接写 Task、Review、Mastery 等业务状态。

### 新主链路

```mermaid
flowchart LR
  A[用户行为/面试回答] --> B[LearningEvent]
  B --> C[EvidenceLedger]
  C --> D[LearningState projector]
  D --> E[PolicyEngine]
  E --> F[InterventionProposal]
  F --> G{用户确认}
  G -->|确认| H[Task/Review/Capability]
  G -->|拒绝或延期| I[记录原因]
  H --> J[结构化结果与新证据]
  I --> C
  J --> B
```

**架构验收：** 同一个用户完成一次面试回答后，系统能够说明“采集了什么证据、如何更新能力状态、为什么提出下一步、用户确认后产生了什么任务、任务结果如何反哺状态”。这条链路不依赖 Agent 名称成立。

## M0：锁定产品与简历叙事

**目标：** 只保留一个主场景：`Resume/JD -> Mock Interview -> Evidence -> Adaptive Follow-up`。

任务：

1. 新增 ADR，明确 Cortex 与另外两个项目的边界。
2. 固定演示脚本：导入目标岗位与简历，生成能力画像，进行一次模拟面试，提交回答，获得带证据的反馈，确认下一步任务，完成任务后看到状态变化。
3. 将 Agent Studio 改名为“自动化运行记录”，从主导航移出；保留调试入口。
4. 删除或延期与演示链路无关的页面、导出、日历、插件市场和泛化知识库功能。

**完成标准：** README、架构图、产品首页、演示脚本使用同一组名词；任何页面不以“多个 Agent 协同”作为用户价值描述。

**简历产物：** 一页架构 ADR + 90 秒演示脚本。

## M1：修复可信测评闭环

**目标：** 先让学习结果可信，再谈 Agent。

任务：

1. 建立 `AssessmentSession`、`QuestionPresentation`、`Attempt` 三层模型。
2. 题目接口永不返回答案；答案、评分 rubric、参考依据只在提交后由后端按权限处理。
3. `submit_answer` 生成结构化 `LearningEvent` 与 `Evidence`，记录题目、回答、评分依据、置信度和来源。
4. `decide_intervention` 在一个事务中完成：提案确认、幂等键、`Task/ReviewSchedule`、领域事件、Outbox 写入。
5. 任务支持 `start/continue/skip/postpone/undo`；完成任务必须生成新的证据事件。
6. 对重复提交、刷新、SSE 断线、拒绝提案和部分失败补齐集成测试。

**完成标准：** 从“回答较弱”到“反馈提案”到“确认任务”到“完成后能力状态变化”全链路可回放，重复操作不产生重复任务或重复副作用。

**简历产物：** 闭环时序图 + 幂等与事务边界说明 + 关键测试结果。

## M2：把 Supervisor-Worker 改成 Capability Runtime

**目标：** 让 Cortex 在架构上与 `cr-agent` 真正分开。

任务：

1. 定义 `Capability.execute(request, context) -> CapabilityResult`，统一声明 input/output schema、工具权限、超时、成本预算、证据来源和副作用类型。
2. 将现有 Worker 包装为能力适配器，例如 `GenerateFollowupQuestion`、`EvaluateAnswer`、`BuildStudyPlan`、`SummarizeEvidence`。
3. 领域层只接收结构化结果，不接收任意 LLM 文本直接改库。
4. 移除业务层对 `ACTIVE_RUNS`、固定 `INTENT_PLAN` 和全局 Supervisor 的依赖。
5. 引入最小持久化 `Job/JobEvent/CapabilityInvocation`，支持 `queued/running/awaiting_approval/succeeded/failed/cancelled`。
6. 增加超时、取消、重试、恢复、成本上限和结果审计；SSE 仅作为事件投影，不作为任务状态源。

**完成标准：** 一个能力可以被 API、任务闭环和离线评测复用；进程重启后任务可恢复；Agent 失败不会破坏学习事件和业务状态。

**简历产物：** Capability contract + Job 状态机 + 故障恢复演示。

## M3：实现“自适应面试教练”垂直场景

**目标：** 用一个真实用户流程证明架构价值。

任务：

1. 导入简历与 JD，抽取岗位要求、项目经历和能力维度，建立可追溯证据。
2. 根据当前能力状态生成首问；回答后根据证据选择追问，不做固定多 Worker 扇出。
3. 反馈拆成：事实证据、能力判断、置信度、改进建议、下一步动作。
4. 用户可接受、拒绝、延期建议；所有选择进入事件账本。
5. 生成今日训练任务，并把完成结果反哺能力状态与下一轮问题难度。
6. 对低置信度结论显示“待验证”，禁止把模型猜测伪装成学习事实。

**完成标准：** 连续三轮面试后，问题难度、追问方向和训练任务会因用户证据变化；页面能展示每个结论的来源。

**简历产物：** 端到端产品截图/录屏 + 一条真实样例数据链路。

## M4：建立区别于 cr-agent 的评测与可观测性

**目标：** 证明系统优化的是“学习效果与决策质量”，不是“报告生成质量”。

任务：

1. 建立 30—50 条脱敏面试场景数据集，包含回答、能力标签、证据和人工判断。
2. 评测：评分一致性、证据覆盖率、追问相关性、干预采纳率、任务完成率、重复副作用率。
3. 增加事件 replay：给定历史事件，重建状态、策略决定和最终提案。
4. 注入 LLM 超时、结构化输出错误、Worker 重启、重复消息和拒绝提案，验证状态不损坏。
5. 记录 request/job/event correlation ID、LLM latency、token cost、失败原因和 capability 版本。
6. 输出一张基线与优化后对比表，不虚构提升数据。

**完成标准：** 任意一次干预都能追溯到证据；任意一次异常都能定位到 job/capability/event；离线评测可重复运行。

**简历产物：** 评测报告 + replay/fault-injection 结果 + 指标面板截图。

## M5：做最小上线级产品面

**目标：** 只补支撑演示和面试追问所需的产品质量。

任务：

1. 保留四个核心页面：`Interview`、`Today`、`Evidence`、`Progress`；Agent 运行记录放二级入口。
2. 补 loading/error/empty/offline/retry、任务取消、失败恢复、键盘操作和移动端最小适配。
3. 本地或私有 Web Beta 增加最小认证、密钥脱敏、上传类型/大小限制、SSRF 防护、request ID 和安全 headers。
4. 不在本阶段实现多租户、公开注册、复杂计费、完整后台和大规模队列集群。
5. 最后统一执行 backend unit/integration、frontend build、Playwright、a11y、故障注入和 Compose smoke test。

**完成标准：** 新用户 3 分钟内完成一次面试闭环；核心错误可解释、可恢复；项目可用一条命令启动并提供演示数据。

**简历产物：** 可运行 Demo、启动说明、测试报告、部署边界说明。

## 明确延期项

- 公开多租户 SaaS、复杂组织权限、计费和插件市场。
- 全量重做所有前端页面、主题和动效。
- 为了“看起来分布式”引入 Redis/RabbitMQ/Kubernetes 集群。
- 把所有 Worker 改名后继续维持 Supervisor 主流程。
- 没有评测数据支撑的“准确率提升”或“用户增长”指标。

## 三个项目的架构区分验收

| 项目 | 主控制单元 | Agent 作用 | 结果闭环 | 面试关键词 |
|---|---|---|---|---|
| `ai-resume-analyzer` | Agentic RAG / 工具循环 | 检索、改写、诊断、生成 | 输出求职内容与分析结果 | RAG、MCP、检索优化、全栈产品 |
| `cr-agent` | Request-scoped Supervisor | 并行专业 Worker | 聚合代码审查报告 | 编排、容错、评测、工程模式 |
| Cortex | LearningEvent + EvidenceLedger + Policy | 受约束 Capability | 状态更新、干预、任务、再学习 | 长期状态、决策闭环、可解释性、replay |
 
只要 Cortex 的主链路仍能被描述成“Supervisor 分发给多个 Worker 再聚合”，架构就没有完成切换；只要主链路是“证据驱动状态更新与干预闭环”，保留 LangGraph 和 Worker 就不构成重复。
