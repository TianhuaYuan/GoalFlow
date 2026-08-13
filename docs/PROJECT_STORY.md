# Cortex 项目故事

> 重写于 2026-08-13，基于最新源码。旧版强调「证据驱动运行时」的架构术语，本版按实际代码结构与实现重述，供面试讲述使用。

---

## 一句话定位

**Cortex** 是一个**本地优先的自适应 AI 学习与面试教练**：把简历 / JD / 面试 / 测验沉淀为**可追溯证据**，用**确定性算法内核**识别跨概念认知盲区、调度复习、演化教学策略，LLM 只负责产出内容与提案，所有关键决策都由确定性代码控制并留痕。

它不是「多放几个 Agent」的聊天 Demo，而是一套**证据驱动 + 人类在环 + 可回放重建**的学习闭环运行时。

---

## 我为什么做这个项目

三个项目是递进关系，Cortex 是第三棒：

1. **ai-resume-analyzer**：Agentic RAG + MCP 的资料分析产品化——解决「怎么用 Agent 做事」。
2. **cr-agent**：Supervisor-Worker 编排与可靠执行——解决「Agent 编排怎么可靠」。
3. **Cortex**：长期状态 + 证据驱动策略 + 用户确认 + 回放评测——解决「Agent 该管什么、不该管什么」。

Cortex 的核心取舍：**把事实（证据）和决策（策略）分开**。事实进事件账本，状态可从证据重放重建；策略只出提案，副作用经用户确认。LangGraph / Worker 降级为「受约束的执行适配器」，不是真相源。

---

## 关键设计决策（每个都能讲清取舍）

### D1. 事件/证据账本作为真相源，而非数据库快照
学习动作产生事件（21 种受控类型），事件带 `correlation_id` / `causation_id` / `idempotency_key` 追踪链，自动投影为 `LearningStateSnapshot`（mastery/uncertainty/error_streak）。**状态不是写出来的，是从证据重放算出来的**——重放一致率是评测指标之一。

> 取舍：多一层事件写入成本，换来可审计、可回放、可迁移。面试价值：能讲事件溯源（event sourcing）与 CQRS 思想。

### D2. 确定性策略内核 + LLM 外壳
- 策略引擎（`policy.py`）纯规则：连续 3 次错误且信心高 → 迁移探针；到期复习 → review。
- 掌握度用 **BKT 贝叶斯更新**（0.95 门控 mastered、0.6 弱项、7 天 10% 时间衰减、弱项任务 importance+1）。
- 复习用 **FSRS 遗忘曲线**（py-fsrs 集成，4 级评分）。
- **LLM 只产提案和内容，不直接改状态**。

> 取舍：不是所有环节都用 Agent——确定性代码更快、更稳、可解释。面试价值：能证明「知道 Agent 的边界」。

### D3. 证据化判卷，防 LLM 放水
`quiz_grader.py`：LLM 只输出「得分点 + 用户答案逐字引用」，**总分由代码计算**（Σscore/Σmax）；`verify_quotes` 用 SequenceMatcher 校验引用是否真实存在于原文（≥90% 顺序匹配），找不到的引用该点降级 0 分。无 LLM 时降级为规则判卷（scry 归一化 + levenshtein 近误判定）。

> 面试价值：能讲「为什么不让 LLM 直接给分」——LLM 会放水，代码算分 + 引用校验把幻觉挡在判卷外。

### D4. 自建 Agent 可靠执行运行时（DB 即事实源）
不依赖 LangGraph 自带流式，自己消费 astream 事件落库 `AgentEvent`：SSE 增量回放 + tail 轮询（断连重连 `?after=` 补齐）、lease/心跳竞态恢复、approve/resume 幂等、token 审计落库。跨重启可回放。

> 面试价值：这是工程上最硬的部分——能讲 lease、事件溯源、SSE 断连恢复、幂等。

### D5. 人类在环，两处
1. **PlanGate**：计划生成后 `interrupt` 打断 → 前端审批卡（内嵌对话流，非弹窗）→ resume 后幂等 apply（仅 draft→active）。
2. **学习干预审批**：策略只出 `InterventionProposal`（draft），用户批准后才创建任务，记录 decision reason + 事件。

> 面试价值：能讲 HITL（Human-in-the-Loop）分级、`langgraph.types.interrupt`、checkpoint 续跑。

### D6. 数据主权 + 双部署
数据默认全本地（`%APPDATA%/CareerCoach/`），BYOK 调 LLM，Obsidian 导出走 **git diff 审批**（预览 → staged → 批准 commit / 放弃 reset）。`desktop`（SQLite+WAL+自动 owner）与 `web_private`（PostgreSQL + Argon2id + JWT + Workspace 隔离 + Provider URL SSRF 防护）双模式。

---

## 分层记忆 / 画像（可追问的点）

- **三层学习者画像**（`meta_coach.py`）：protocols（仅用户明确提出的要求）/ stable_patterns（每条必须附证据，≥2 条独立证据才升级）/ observations（只记场景+行为，不命名不归类）。**无证据的「稳定模式」降级回观察层，防编造画像**。
- **对话压缩**（`conversation_compressor.py`）：anything-llm cannonball 15/15/70 token 预算 + NextChat 字符级 token 估值 + cherry-studio 原子 turn 切分（不拆散 tool_calls 原子对）。

---

## 可演示的证据链

1. 自测 / 模拟面试 → 产生 `quiz.completed` / `interview.turn_submitted` 事件 + Evidence
2. → 状态投影更新 mastery / error_streak
3. → 策略引擎出 `InterventionProposal`（或 PlanGate 审批卡）
4. → 用户确认 → 创建 `LearningTask`
5. → SSE 断开按 cursor 补发；worker 重启 stale job → recoverable
6. → Obsidian 导出带走全部资料

---

## 规模事实

- 后端 43 张表 / 约 1.78 万行 Python / 187 用例 / 38 测试文件
- 前端 React 19 工作台约 4500 行 / 14 页面 / 双 SSE 协议
- 21 种学习事件 / 4 种 Agent intent / 7 类 Worker / 3 种学习算法（BKT/FSRS/Reflexion）+ MRI
