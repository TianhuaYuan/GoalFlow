# vendor/ 深读报告 + M0-8 升级机会矩阵

> 生成时间：2026-08-04。对 `vendor/` 18 个从 GitHub 拉取的项目逐一深读（真实源码，非 README），提取可直接复用的代码/算法/架构，并逐项核对 M0-M8 已实现功能的复用完整度。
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
| lobe-chat | `packages/agent-runtime/src/groupOrchestration/GroupOrchestrationSupervisor.ts` | **决策大脑**：纯函数 `decide(result,state)→SupervisorInstruction`（speak/broadcast/delegate/execute_task(s)/finish + maxRounds） |
| cline | `sdk/packages/core/src/extensions/tools/team/multi-agent.ts` | **团队骨架**：`AgentTeam`（runParallel/runSequential/runPipeline/createWorkerReviewerTeam）+ `AgentTeamsRuntime`（任务板+dependsOn 依赖+异步 run 队列+指数退避+邮箱+进度上报+outcome 评审收敛+exportState/hydrateState 持久化+recoverActiveRuns 崩溃恢复） |
| anything-llm | `server/utils/agents/aibitat/index.js` | `handleAsyncExecution` supervisor 主循环（工具重排+深度上限+function-not-found 重试） |
| lobe-chat | `packages/agent-runtime/src/core/runtime.ts` | `AgentRuntime` Plan→Execute 执行引擎（executor 注册表 + maxSteps + forceFinish + 经 Operation 拿 AbortController） |

### M8 用量面板
| 来源 | 文件 | 可复制 |
|---|---|---|
| lobe-chat | `packages/agent-runtime/src/core/UsageCounter.ts` | `UsageCounter.accumulateLLM/accumulateTool`：token+cost 累加、byModel 分模型明细、mergeModelUsage 18 字段 |
| lobe-chat | `src/utils/operationUsageMetrics.ts` | 归因到 Operation 的 usage 累加（透传子 agent 花销） |
| anything-llm | `server/utils/helpers/chat/LLMPerformanceMonitor.js` | `measureStream`：合并上报 usage + outputTps + 时间戳 |
| recharts | — | Treemap 占比（`type="nest"` 可下钻）+ 堆叠 Area 趋势 + RadialBarChart 预算 gauge（数据接口 `/api/usage/summary` 已就绪） |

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

## 四、多 Agent 编排最优组合（跨项目）

- **Python 直接复制（主力）**：cr-agent `BaseWorker`（模板方法+三层容错+SSE token）+ `supervisor/{graph,state}.py`（图装配+operator.add+迭代熔断）+ `api/reviews.py`（SSE 事件流）
- **决策大脑（移植）**：lobe-chat `GroupOrchestrationSupervisor.decide()`（round/maxRounds + speak/broadcast/delegate/execute_task/finish 指令集）
- **团队骨架（移植）**：cline `AgentTeamsRuntime`（任务板 + dependsOn + run 队列 + 邮箱 + 进度上报 + outcome 评审收敛 + 持久化）
- **过程面板数据源（移植）**：cline `TeamProgressSummary` 事件协议（run/task/outcome 三态枚举）
- **worker 内核（复用现有服务 + 升级算法）**：PatternMiner（mri.run_mri_parallel + scry 分类）、MasteryJudge（quiz_grader + Feynman-Loop 证据 + tutor-mcp BKTUpdate）、MetaCoach（evolve_policy + tutor-mcp OLM 证据阶梯）、Planner（plan_generator + tutor-mcp phase_fsm 决策）
- **需自建（唯一）**：checkpoint（AsyncSqliteSaver）、human-in-the-loop（interrupt/resume/approve）、事件落库回放

## 五、复用规范（后续开发必须遵守）

1. **先查本报告**：任何新功能/升级，先在本报告找对应 vendor 来源，有则可复制/移植，无才自研
2. **同语言直接复制**：Python 项目（cr-agent、Feynman-Loop、py-fsrs）代码直接复制 + 适配
3. **跨语言移植**：TS/Go/Rust（lobe-chat/cline/anything-llm/cherry-studio/NextChat/scry/tutor-mcp）照搬成熟设计到 Python/TS，标注来源
4. **已有服务是业务逻辑**：worker/编排层包现有服务，不重写业务
5. **复制后**：在代码 docstring 标注来源（如"精简自 cr-agent"、"设计自 lobe-chat"），保持现有标注惯例
6. **深读优先级**：遇到未深读的新 vendor 项目，先深读再集成
