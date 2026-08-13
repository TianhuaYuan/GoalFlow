# Cortex 演示脚本

> 更新于 2026-08-13。基于最新前端路由（Chat `/`、Dashboard `/dashboard`、Agent Studio `/agent` 等）。

---

## 90 秒版（核心链路）

1. **Chat `/`**：一句话演示对话流——提问后 SSE 流式打字机 + `<think>` 推理块折叠。
2. **Dashboard `/dashboard`**：今日任务 + 目标进度 + 每日复盘 + 专注计时。
3. **Interview `/interview`**：选主题 → 创建 session → 回答 → 证据化评分反馈（确定性 baseline）。
4. **Quiz `/quiz`**：生成题目 → 作答 → 证据化判卷（得分点 + 引用）→ 掌握度更新。
5. **Insights `/insights`**：运行 MRI → 盲区画像（费曼 7 类缺口）→ 迁移探针验证。
6. **Agent Studio `/agent`**：启动一个 `mri` / `weekly_report` 运行 → 进度节点 + 工具卡 + SSE 事件流；展示 `plan_generate` 的**审批卡**（人类在环）。
7. **Export `/export`**：Obsidian 预览 diff → 批准导出（git diff 审批）→ 数据主权。

## 5 分钟版（深讲可靠性）

1. **BYOK Provider**（Settings）：配置 provider（DeepSeek/OpenAI/Ollama），连接测试，说明 key 不落前端。
2. **计划生成 + 审批**（Roadmap → `/agent` plan_generate）：展示 research → quality gate → planner → **PlanGate interrupt 审批卡**（批准/拒绝，draft→active 幂等）。
3. **模拟面试**（Interview）：三轮自适应追问（证据不足 → 追问关键取舍；已有基础 → 验证迁移能力）。
4. **证据回溯**：`GET /api/agent/runs/{id}` 事件链 + `learning_events/evidence` 审计——Attempt → LearningEvent → Evidence → State。
5. **干预审批**（RightPanel）：策略出 proposal（如 transfer_probe）→ 批准创建任务。
6. **故障恢复**：SSE 断连重连（`?after=` 补齐）；worker 重启 stale job → `recoverable` → retry。
7. **数据主权**（Export）：Obsidian 三区导出 + git diff 审批；备份 zip；掌握度 CSV/PDF。

## 面试讲解主线

「**长期状态 + 可解释决策**」：证据 → 状态投影 → 确定性策略 → 干预 → 新证据。Agent 只是**受约束的能力执行器**，不是决策者——这是与普通聊天 Demo 的本质区别。
