> **状态：已归档（2026-08-13）**。本文为历史决策/过程文档，保留供演进上下文参考；当前实现以 `docs/ARCHITECTURE.md` 与最新源码为准。

# vendor/ 深读报告 + M0-8 升级机会矩阵

> 生成时间：2026-08-04。对 `vendor/` 18 个从 GitHub 拉取的项目逐一深读（真实源码，非 README），提取可直接复用的代码/算法/架构，并逐项核对 M0-M8 已实现功能的复用完整度。
> **2026-08-05 补档**：新增 `vendor/AgentWebUI/` 5 个 **Agent 前端/UI** 项目深读（CopilotKit / agent-ui / assistant-ui / hermes-webui / lobe-chat），见「二」新增小节与「三」矩阵新增行。
> **项目规范**：本报告是"复用优先"的权威索引——后续任何开发，先查本报告找可复制来源，不自研重写。

## 一、18 项目总览

| 项目 | 语言 | 定位 | 可复用级别 |
|---|---|---|---|
| **NextChat** | TS/Tauri | 多端聊天前端 | ★★★ 直接移植（复合 key/流式渲染/上下文预算） |
| **anything-llm** | JS/Node | RAG 聊天服务 | ★★★ 直接移植（密钥加密/cannonball/用量埋点/模型路由） |
| **cherry-studio** | TS/Electron | 桌面聊天客户端 | ★★★ 直接移植（janitor 压缩/defineProvider/token 估值） |
| **cline** | TS/VSCode | 编码 agent | ★★★ 直接移植（AgentTeamsRuntime 完整团队运行时） |
| **lobe-chat** | TS/Next.js | 聊天平台 | ★★★ 直接移植（Operation 状态机/GroupOrchestrationSupervisor/UsageCounter） |
| **pyBKT** | Python | BKT 掌握度 | ★★ 算法级（滤波公式；单用户场景建议用 tutor-mcp BKTUpdate） |
| **py-fsrs** | Python | FSRS 复习调度 | ★★ 已集成（reschedule_card/retrievability/Optimizer 未提取） |
| **scry** | Rust | 学习内核 | ★★ 移植级（确定性 Grader/rubric 判分/前置解锁/队列） |
| **Feynman-Loop** | Python | 费曼复习循环 | ★★★ 直接复制（证据校验/probe 缺口/gated_next_due/迁移门控） |
| **tutor-mcp** | Go | 自适应教学引擎 | ★★★ 移植级（phase_fsm/BKTUpdate/选择管线/OLM） |
| **feynman-tutor** | md | 导师 persona | ★★ prompt 级（三层笔记/判断式教学/交接契约） |
| **feynman-skill** | md | 费曼思维框架 | ★★ prompt 级（fallback 树/CHECKPOINT 硬闸） |
| **obsidian-knowledge-agent** | md | Obsidian 知识整理 | ★★ 部分落地（分档/导航链/canvas/校验/自进化未落地） |
| **shadcn-ui** | TS/Tailwind | 组件+设计 token | ★★ 移植级（radius 派生/focus ring/.dark/组件 CSS 骨架） |
| **xyflow** | TS/React | 有向图渲染 | ★★ 已用（dagre 布局/自定义 node/MiniMap 未用） |
| **recharts** | TS/React | 图表库 | ★★ 已用（Treemap 占比/堆叠趋势/gauge 未用；vendor 空仓库） |
| **fpdf2** | Python | PDF 生成 | ★★ 已用（Table 表格/回退字体/markdown 未用） |
| **cr-agent** | Python | 兄弟项目（不在 vendor/） | ★★★ Python 直接复制（BaseWorker/Supervisor 图/SSE/retry） |

## 二、可复制代码索引（按 Cortex 功能归类）

### M1 LLM provider 配置
| 来源 | 文件 | 可复制 |
|---|---|---|
| NextChat | `app/utils/model.ts` | `getModelProvider()` 解析 `model@provider` 复合 key；`collectModelTable()` 模型表（`-model`禁用/`+model`启用/别名/`all`） |
| cherry-studio | `packages/provider-registry/src/providers/types.ts` | `defineProvider()` + `openaiCompatible()` 声明式 provider 元数据 schema |
| anything-llm | `server/utils/EncryptionManager/index.js` | `EncryptionManager` aes-256-cbc 密钥加密（key+salt 持久化，`hex:iv` 格式） |
| anything-llm | `server/utils/AiProviders/modelRouter/index.js` | 四级模型路由（calculated→LLM→sticky→fallback） |
| lobe-chat | `packages/model-bank/src/const/modelProvider.ts` | `enum ModelProvider`（100+ provider 枚举）+ runtimeMap |

### M5 对话/流式（前端）
| 来源 | 文件 | 可复制 |
|---|---|---|
| lobe-chat | `src/store/chat/slices/operation/actions.ts` | **Operation 状态机**：startOperation/complete/cancel（父子取消+AbortController）+ 消息队列 + 40+ OperationType |
| lobe-chat | `packages/fetch-sse/src/fetchSSE.ts` | 全类型化 SSE：分事件分发 + 打字机动画 + 300ms 缓冲 + abort 归一 + onFinish 聚合 usage/toolCalls |
| lobe-chat | `packages/model-runtime/src/helpers/parseToolCalls.ts` | 流式工具增量合并（按 id/index，并行工具，首帧 name 空补名） |
| NextChat | `app/utils/chat.ts` | `streamWithThink` SSE 流式循环 + `requestAnimationFrame` 打字机 + `<think>` 推理态 + onopen 401 处理 |
| NextChat | `app/client/controller.ts` | `ChatControllerPool` AbortController 注册表（add/stop/stopAll/hasPending） |

### 对话上下文压缩
| 来源 | 文件 | 可复制 |
|---|---|---|
| cherry-studio | `packages/aiCore/src/core/context/janitor.ts` | **最精**：`groupIntoTurns`（工具对原子化）、`summarizeHistory`（预算驱动管线 + 大 tool-result 转元数据桩 + 附件转占位）、`Janitor` 滚动预算 |
| cherry-studio | `packages/aiCore/src/core/context/durableCompaction.ts` | `planCompaction`（{system,toSummarize,toKeep} 摘要插 user 消息，Claude Code 风格） |
| cherry-studio | `packages/aiCore/src/core/context/truncator.ts` | `truncateToolResults` 结构化截断（head/marker/tail） |
| anything-llm | `server/utils/helpers/chat/index.js` | `cannonball` 15/15/70 预算划分 + 中间双向删 token 保留头尾 |
| lobe-chat | `packages/agent-runtime/src/executors/compressContext.ts` | 最全：建组→压缩 prompt→流式摘要→rollback→UsageCounter 记账 |
| NextChat | `app/utils/token.ts`、cherry `aiCore/.../tokenUtils.ts` | `estimateTokenLength`（ASCII 0.25/其他 0.5/CJK 1.5）零依赖估值 |

### Agent 编排（多 Agent Supervisor）
| 来源 | 文件 | 可复制 |
|---|---|---|
| **cr-agent**（Python） | `services/workers/base.py`、`supervisor/{graph,state}.py`、`api/reviews.py`、`core/{retry,common,tracing}.py` | **同语言直接复制**：BaseWorker 模板方法、图装配+operator.add+迭代熔断、SSE 事件流、retry/extract_json_array |
| lobe-chat | `vendor/desktop/lobe-chat/packages/agent-runtime/src/groupOrchestration/{GroupOrchestrationSupervisor,types}.ts` | **决策大脑**：`decide()` 决策表（8 输入 × 8 输出，无副作用逻辑但需显式维护 round/skipCallSupervisor 状态，非纯函数）；详见下方「编排设计要点」 |
| cline | `vendor/desktop/cline/sdk/packages/core/src/extensions/tools/team/multi-agent.ts` + `sdk/packages/shared/src/{team/types,rpc/team-progress}.ts` | **团队骨架**：`AgentTeam`（runParallel/runSequential/runPipeline/createWorkerReviewerTeam）+ `AgentTeamsRuntime`（任务板+dependsOn 依赖+异步 run 队列+指数退避+邮箱+进度上报+outcome 评审收敛+exportState/hydrateState 持久化+recoverActiveRuns 崩溃恢复）；五态枚举 + TeamProgressSummary 投影见下方「编排设计要点」 |
| anything-llm | `server/utils/agents/aibitat/index.js` | `handleAsyncExecution` supervisor 主循环（工具重排+深度上限+function-not-found 重试） |
| lobe-chat | `packages/agent-runtime/src/core/runtime.ts` | `AgentRuntime` Plan→Execute 执行引擎（executor 注册表 + maxSteps + forceFinish + 经 Operation 拿 AbortController） |

#### 编排设计要点（lobe-chat × cline，2026-08-05 深读补充）

**lobe-chat `GroupOrchestrationSupervisor.decide()`**（决策表可 1:1 移植为 Python 纯函数）

- 输入 `ExecutorResult` 8 变体：`init` / `supervisor_decided{decision, params, skipCallSupervisor?}` / `agent_spoke{agentId, completed}` / `agents_broadcasted{agentIds[], completed}` / `task_completed{agentId, error?, result?, success}` / `tasks_completed{results[]}` / `delegated{agentId, completed}`；decision 词汇 = `speak|broadcast|delegate|execute_task|execute_tasks|finish`
- 输出 `SupervisorInstruction` 8 变体：`call_supervisor{round}` / `call_agent{agentId}` / `parallel_call_agents{agentIds[], disableTools?=true}`（=广播扇出）/ `exec_async_task` / `exec_client_async_task` / `batch_exec_async_tasks{tasks[]}`（=批量扇出，对应 LangGraph `Send`）/ `delegate{agentId}` / `finish{reason}`
- **round/maxRounds 语义**：`round` 数的是「supervisor 被再次征询的次数」而非执行步数（与 runtime `maxSteps` 执行步数上限是两层独立机制）；每完成一轮 agent 动作 `round++`，`round >= maxRounds` → finish `max_rounds_exceeded`
- **skipCallSupervisor 逃生门**：supervisor 可在 payload 声明"这轮动作做完就结束"，不再回环 supervisor
- 状态收敛：把 `round`/`skipCallSupervisor` 提为显式状态字段后，决策逻辑即确定性纯函数

**cline `AgentTeamsRuntime` + `team-progress.ts`**

- 五态枚举（跨语言移植的载荷契约，Python 侧用 `Enum`/`Literal` 对齐）：
  - member：`idle|running|stopped`；task：`pending|in_progress|blocked|completed`
  - run：`queued|running|completed|failed|cancelled|interrupted`（本项目 SSE run_status 对齐此枚举）
  - outcome：`draft|in_review|finalized`；outcome fragment：`draft|reviewed|rejected`
- **run 队列调度**：`maxConcurrentRuns` 默认 2（有界并发）；`startTeammateRun→queued→running→completed/failed/cancelled/interrupted`；`selectNextDispatchableQueuedRun` 优先级降序 + `nextAttemptAt` 未到期跳过 + setTimeout 定时唤醒；重试退避 `min(30000, 1000*2**retryCount)`；2s heartbeat；mission log「N 步 OR M ms」双阈值节流防事件洪泛
- **任务板 dependsOn**：`isReady = status=='pending' && !assignee && blockedBy.empty`；`claimTask` 前置断言所有依赖 completed
- **outcome 评审收敛门**：`requiredSections` → 每个 section 必须 ≥1 条 `reviewed` fragment 才能 `finalize`（多 worker 产出→评审→收敛成最终成果的可移植闭环）
- **`TeamProgressSummary`**（`buildTeamProgressSummary` 是纯函数，从 TeamRuntimeState 派生）：`members/tasks/runs/outcomes/fragments` 各含 `total + byStatus` 计数 + `blockedTaskIds[]/readyTaskIds[]/completionPct/activeRunIds[]/missingRequiredSections[]/finalizedPct`——正好命中 M8 过程面板数据源
- **崩溃恢复**：`exportState/hydrateState` 持久化 + `recoverActiveRuns` 把中断 run 重新入队，恢复消息要求"先检查当前 workspace 状态、避免重复已完成工作"（配合 checkpoint 实现）

### M8 用量面板
| 来源 | 文件 | 可复制 |
|---|---|---|
| lobe-chat | `packages/agent-runtime/src/core/UsageCounter.ts` | `UsageCounter.accumulateLLM/accumulateTool`：token+cost 累加、byModel 分模型明细、mergeModelUsage 18 字段 |
| lobe-chat | `src/utils/operationUsageMetrics.ts` | 归因到 Operation 的 usage 累加（透传子 agent 花销） |
| anything-llm | `server/utils/helpers/chat/LLMPerformanceMonitor.js` | `measureStream`：合并上报 usage + outputTps + 时间戳 |
| recharts | — | Treemap 占比（`type="nest"` 可下钻）+ 堆叠 Area 趋势 + RadialBarChart 预算 gauge（数据接口 `/api/usage/summary` 已就绪） |

### Agent UI 前端（AgentWebUI 5 项目，2026-08-05 深读新增）

> `vendor/AgentWebUI/` 于 2026-08-05 新增，全部是 **Agent 聊天/编排前端**。4 个 MIT（agent-ui / assistant-ui / CopilotKit / hermes-webui）可放心复制；**lobe-chat 是 LobeHub Community License**（Apache-2.0 加"衍生需商业授权"），组件代码复制需谨慎——纯模式/算法（rAF 打字机/滚动状态机/用量估算）无版权问题。
> 五家共识：**事件驱动流式状态机 + 工具/推理/溯源三段式消息布局 + 审批卡就地渲染**。Cortex 后端多 Agent 已就绪，缺的正是这层前端。

| 项目 | 技术栈 | 定位 | 可复用级别 |
|---|---|---|---|
| **agent-ui** | Next.js + TS + shadcn + Zustand | Agno 聊天模板（72 文件小而精） | ★★★ 事件流状态机 + 三段式消息布局直接抄 |
| **assistant-ui** | React monorepo | AI 聊天组件库 | ★★★ part 消息模型 + 工具卡片 + 生成式 UI + 打字机 |
| **CopilotKit** | React/框架中立 | Agent-native 框架 | ★★★ 审批卡内嵌 + 状态渲染去重 + SSE 快照/节流 |
| **hermes-webui** | Python + 原生 JS | Hermes Agent 三栏 WebUI | ★★★ context-ring + composer footer + 三栏布局 |
| **lobe-chat** | React monorepo | 聊天框架（编排已深读过） | ★★ 前端层纯逻辑可搬（rAF 打字机/吸底/用量），组件谨慎 |

**可复制代码索引（前端套件，Cortex `frontend/src/` 对应）**

| 能力 | 来源 | 文件 | 说明 |
|---|---|---|---|
| 流式事件状态机 | agent-ui | `src/hooks/useAIResponseStream.tsx` + `useAIStreamHandler.tsx` | 增量 JSON 解析（花括号计数）+ 事件→消息状态机（delta 追加/tool_call 按 id 去重合并/reasoning 累积） |
| LangGraph 流合并 | assistant-ui | `packages/react-langgraph/src/LangGraphMessageAccumulator.ts` | 按 message.id Map 合并 + 与快照对账（chunk 追加/remove/全清）——Cortex 同栈直接移植 |
| rAF 打字机 | assistant-ui | `packages/react/src/utils/smooth/useSmooth.ts` | `requestAnimationFrame` + drainMs(250) 均摊积压 + maxCharIntervalMs(5ms) 最慢速率 + reduced-motion 禁用，纯 hook |
| rAF 打字机（备选） | lobe-chat | `packages/fetch-sse/src/fetchSSE.ts` `createSmoothMessage` | `outputQueue` 按字符入队 + rAF 循环 + 动态速度，纯 TS 无依赖 |
| 自动吸底 + 用户锁 | lobe-chat | `src/hooks/useAutoScroll.ts` | rAF 双帧：贴底 + 重置标记；用户上滚 20px 阈值锁定，流式结束保位 |
| 工具调用卡片 | assistant-ui | `packages/ui/src/components/assistant-ui/{tool-fallback,tool-group}.tsx` | 折叠卡片 = 状态图标 + 工具名 + 时长（`useToolCallElapsed` 每秒 tick）+ args/result `<pre>` + 审批按钮组 |
| 工具时长 hook | assistant-ui | `packages/react/src/hooks/useToolCallElapsed.ts` | 每秒 tick 计时 |
| 审批卡内嵌对话流 | CopilotKit | `react-core/src/v2/hooks/use-interrupt.tsx` + `core/interrupt-state.ts` | 审批卡**作为活动消息在对话流就地渲染**（非弹窗）→ respond 序列化回灌 → resume；多 interrupt 按 id 逐条响应。Cortex plan_gate 审批卡的理想前端形态 |
| 状态渲染去重 | CopilotKit | `react-core/src/hooks/use-coagent-state-render-bridge.tsx` | message-id claim + 快照锁定，防流式更新闪空/多轮重复渲染 |
| SSE 快照/节流 | CopilotKit | `core/src/core/core.ts` | `MESSAGES_SNAPSHOT` 全量回灌 + leading/trailing 节流 + queueMicrotask 批量 forceUpdate |
| context-ring | hermes-webui | `static/ui.js` `_syncCtxIndicator`（L6581-6699） | SVG 圆环（周长 2πr，`stroke-dashoffset` 动画）+ **`last_prompt_tokens` 口径**（#1436：绝不累计 input_tokens，跨轮 >100%）+ 50/75% 阈值变色 + tooltip |
| 数字滚动 | lobe-chat | `packages/shared-tool-ui/src/components/AnimatedNumber.tsx` | rAF + easeOutCubic，纯组件 |
| token 分类进度条 | lobe-chat | `features/Conversation/.../Usage/UsageDetail/TokenProgress.tsx` + `ChatInput/ActionBar/Token/TokenTag.tsx` | input/output/cache/工具分类多色进度条 + 实时估算（>50% 才显示） |
| markdown/代码渲染 | CopilotKit | `react-ui/src/components/chat/{Markdown,CodeBlock}.tsx` | react-markdown+GFM+sanitize + 流式光标 ▍；代码块高亮+复制 |
| agent 活动双模式 | hermes-webui | `static/messages.js` `_wireSSE`（事件矩阵）+ `panels.js` | Compact Worklog（折叠成 "N tools"）/ Transparent Stream（逐事件可展开+时间戳）/ Hide all |
| 三栏学习工作台 | hermes-webui | `static/index.html` L153-1710 + `style.css` | 左 nav rail + 左资源树 + 中学习计划/对话 + 右材料预览；resize-handle + localStorage 记忆折叠态 + master-detail |

**关键设计要点（前端落地）**

- **流式渲染不逐字重渲染整条**：增量 delta 追加（`lastMessage.content += chunk`），非字符串内容包成 json 代码块；rAF 批量出队减 React 重渲染。
- **工具调用状态机**：`ToolCallStarted` 先插入（立即反馈）→ `ToolCallCompleted` 合并结果/耗时；`isArgumentsStreaming` = JSON 解析失败即参数仍在流式；组级 `WorkflowCollapse` 折叠（collapsed/semi/full 三级，流式时自动折叠）。
- **审批即"工具审批门"**：approval 字段 `allow-once/allow-always/reject-once/reject-always` + `confirm` 二次确认 + `grants` 权限声明；前端 `respondToApproval` 回灌 → LangGraph `Command(resume)` 续跑（Cortex plan_gate 已具备后端）。
- **消息模型**：assistant-ui `ThreadMessage.content` 是 **part 数组**（text/reasoning/tool-call/source/file/data/generative-ui 判别联合），每条带 `status`（running/requires-action/complete/incomplete）+ `timing`（token 数/TPS）——ChatBox 增量改造可对齐此模型。

### M4/M5/M6 学习算法内核
| 来源 | 文件 | 可复制 |
|---|---|---|
| tutor-mcp | `algorithms/bkt.go::BKTUpdate` | **~30 行单步贝叶斯滤波**替换 adaptive.py ±0.15 线性步进（随证据收敛的 P(L)，在线无 EM） |
| tutor-mcp | `engine/phase_fsm.go` | 学习者进度 FSM（DIAGNOSTIC→INSTRUCTION→MAINTENANCE） |
| tutor-mcp | `engine/{gate,concept_selector,action_selector,olm}.go` | 选择管线（反重复窗口/信息增益/前沿/证据阶梯五档） |
| pyBKT | `source-py/pyBKT/models/Model.py` | `learns/guesses/slips` 按题型区分、`coef_` 读写 + `fixed` 锁参、EM 拟合（多主题小数据慎用） |
| scry | `crates/memory-engine-core/src/{grading,rubric,progression,queue}.rs` | 确定性 Grader（NFKD 归一化+等价组+levenshtein 近误）、rubric-LLM（confidence_floor 0.85）、前置解锁/抑制、队列分离 pass |
| Feynman-Loop | `feynman_loop/{verification,scheduling,loop}.py` | `evidence_supported`（SequenceMatcher ≥90% in-order，优于当前 `_normalize` 子串）、`gated_next_due` 防回音、`TRANSFER_GATE=0.6`/`REMEDIATION_GATE`、probe 缺口回灌 |
| py-fsrs | `fsrs/{scheduler,card,optimizer}.py` | `reschedule_card`（批量迁移）、`get_card_retrievability`（暴露逐卡可提取率）、`Optimizer`（用户级 21 权重拟合） |

### M7 导出 + 前端整体
| 来源 | 文件 | 可复制 |
|---|---|---|
| obsidian-knowledge-agent | `references/ingestion-workflow.md` | 7 阶段 workflow + Capture/Small/Full 分档 + 导航链 + concept canvas + wikilink 校验 + self-evolution |
| fpdf2 | `fpdf/table.py` | `Table`（表头/斑马纹/跨页重复表头/col_widths）+ `set_fallback_fonts`（中英混排）+ `multi_cell(markdown=True)` |
| xyflow | `examples/react/src/examples/{Layouting,CustomNode}/index.tsx` | dagre 分层布局 + MarkerType.ArrowClosed + 自定义 node（progress 条）+ MiniMap |
| shadcn-ui | `apps/v4/app/globals.css`、`registry/themes.ts` | radius 单一基准派生（sm=×0.6..4xl=×2.6）、语义 token（缺 `--popover/--ring/--chart-1..5`）、统一 focus ring、`.dark` 深浅色 |

## 三、M0-8 复用现状 + 升级落地矩阵

> 升级状态更新于 2026-08-04（13 批次全部完成，后端 135 测试全绿 + 前端 build 通过）。

| 功能模块 | 当前复用来源 | 升级落地（批次） | 待后续 |
|---|---|---|---|
| M1 LLM/SSE/token | Cherry/NextChat 统一 client、ai-resume-analyzer retry/breaker | ✅ usage request_id 去重（5）；✅ model@provider 复合 key（5）；✅ SSE seq/ts/epoch（5）；✅ 前端 think 推理态 + epoch 乱序（13） | keyring 加密（M9 桌面阶段） |
| M2 模型/onboarding | 自研 | — | — |
| M3 计划+审批 | tutor-mcp 确定性内核 | ✅ DuckDuckGo 真实联网搜索（6）；✅ 三门控+diff（6） | — |
| M4 自适应 | Feynman-Loop 证据评分、tutor-mcp 门控 | ✅ **BKTUpdate 贝叶斯后验**（1，tutor-mcp/pyBKT） | — |
| M5 MRI/问答/知识库 | feynman-skill 7 类缺口、obsidian ingest、AnythingLLM/Cline | ✅ 跨概念聚类（7）；✅ 知识库归图谱 + 两类缺口（7）；✅ cannonball 15/15/70（3）；✅ fillSourceWindow 引用回填 + janitor 工具原子化（10） | — |
| M6 FSRS/审批/费曼 | py-fsrs、Feynman-Loop | ✅ evidence_supported 90%（2）；✅ probe 回灌 + gated_next_due + TRANSFER_GATE（2）；✅ retrievability + reschedule_card（8）；✅ scry 归一化/近误判分（11） | Optimizer（torch 依赖，M9 可选） |
| M7 图谱/Obsidian/备份 | obsidian-knowledge-agent、React Flow | ✅ fpdf2 Table（4）；✅ vault 分档/导航链/分单元（4）；✅ 三区分离 raw/curated（12） | git diff 审批（多 Agent 阶段） |
| M8 Meta-Coach/复盘/用量 | tutor-mcp 策略版本化 | ✅ 三层记忆画像（12）；✅ recharts 用量面板 Treemap/gauge/趋势（9）；✅ by_model 记账（13）；✅ SkillGraph dagre/自定义 node/MiniMap（9） | 多 Agent Supervisor（下阶段主任务） |
| 对话压缩 | AnythingLLM/Cline/cherry | ✅ 15/15/70 预算 + token 估值（3） | — |
| 证据校验 | Feynman-Loop | ✅ verify_quotes 升级（2） | — |
| 迁移探针 | Feynman-Loop | ✅ TRANSFER_GATE + 弱链重排（2） | — |
| key 打码 | cherry-studio | ✅（打码决策测试对齐） | 明文存储（keyring 待 M9） |
| 前端 token | shadcn-ui | ✅ radius 派生 + focus ring + .light（4） | Dialog/Sheet 组件（可选） |
| Agent 前端套件 | agent-ui/assistant-ui/CopilotKit/hermes-webui/lobe-chat | ✅ 2026-08-05 深读（5 项目）；移植：rAF 打字机 + 自动吸底 + 工具/推理卡片 + 审批卡内嵌对话流 + context-ring + AnimatedNumber/TokenProgress | 生成式 UI（LLM→catalog allowlist 渲染，M9 可选）；三栏工作台重构（可选） |

## 四、多 Agent 编排最优组合（跨项目）

- **Python 直接复制（主力）**：cr-agent `BaseWorker`（模板方法+三层容错+SSE token）+ `supervisor/{graph,state}.py`（图装配+operator.add+迭代熔断）+ `api/reviews.py`（SSE 事件流）
- **决策大脑（移植）**：lobe-chat `GroupOrchestrationSupervisor.decide()`（round/maxRounds + speak/broadcast/delegate/execute_task/finish 指令集）
- **团队骨架（移植）**：cline `AgentTeamsRuntime`（任务板 + dependsOn + run 队列 + 邮箱 + 进度上报 + outcome 评审收敛 + 持久化）
- **过程面板数据源（移植）**：cline `TeamProgressSummary` 事件协议（run/task/outcome 五态枚举取值 + 字段结构见「编排设计要点」；`buildTeamProgressSummary` 纯函数可直接移植）
- **worker 内核（复用现有服务 + 升级算法）**：PatternMiner（mri.run_mri_parallel + scry 分类）、MasteryJudge（quiz_grader + Feynman-Loop 证据 + tutor-mcp BKTUpdate）、MetaCoach（evolve_policy + tutor-mcp OLM 证据阶梯）、Planner（plan_generator + tutor-mcp phase_fsm 决策）
- **需自建（唯一）**：checkpoint（AsyncSqliteSaver）、human-in-the-loop（interrupt/resume/approve）、事件落库回放

## 五、复用规范（后续开发必须遵守）

1. **先查本报告**：任何新功能/升级，先在本报告找对应 vendor 来源，有则可复制/移植，无才自研
2. **同语言直接复制**：Python 项目（cr-agent、Feynman-Loop、py-fsrs）代码直接复制 + 适配
3. **跨语言移植**：TS/Go/Rust（lobe-chat/cline/anything-llm/cherry-studio/NextChat/scry/tutor-mcp）照搬成熟设计到 Python/TS，标注来源
4. **已有服务是业务逻辑**：worker/编排层包现有服务，不重写业务
5. **复制后**：在代码 docstring 标注来源（如"精简自 cr-agent"、"设计自 lobe-chat"），保持现有标注惯例
6. **深读优先级**：遇到未深读的新 vendor 项目，先深读再集成
7. **License 核查**：复制前确认仓库 license——**lobe-chat 是 LobeHub Community License（非纯 MIT）**，组件代码复制需评估；agent-ui / assistant-ui / CopilotKit / hermes-webui 均为 MIT 可放心复制
