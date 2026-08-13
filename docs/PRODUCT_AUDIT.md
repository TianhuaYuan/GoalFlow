# Cortex 产品对抗性审查

> 更新于 2026-08-13。基于当前 14 个前端页面（路由）逐一审视用户任务、护栏与剩余风险。

---

## 1. 页面风险矩阵

| 页面 | 用户任务 | 现有护栏 | 剩余风险 |
|---|---|---|---|
| Chat `/` | 上下文问答 | SSE 流式、think 块折叠、附件（PDF/TXT/MD≤10MB）、语音输入、本地运行声明 | 无 LLM 时对话质量下降；内容可能出错（页脚已声明） |
| Agent Studio `/agent` | 观察/审批/恢复 Agent 运行 | 进度节点、工具卡、审批卡、运行历史、刷新后事件重放、断连重试 | LLM 输出不稳定；审批误操作（有幂等守卫） |
| Dashboard `/dashboard` | 学习概览/专注/随手记 | 并行加载降级空态、onboarding 引导 | 数据量大时首屏慢 |
| Roadmap `/roadmap` | 目标→调研→计划→审批 | 计划 diff 展示、draft→active 审批、验收标准内联编辑 | 生成失败降级模板（可演示） |
| Tasks `/tasks` | 今日任务执行 | 乐观更新、完成/撤销/延期/逾期标记 | 无离线队列（本地单机影响小） |
| Interview `/interview` | 模拟面试 | 自适应追问、证据化评分 | 确定性 baseline 评分较粗 |
| Quiz `/quiz` | 自测 | 证据化判卷、错题本 | 无 LLM 时简答题中性待人工 |
| Revision `/revision` | 间隔重复 | FSRS 4 级评分、到期队列 | 无（算法成熟） |
| Feynman `/feynman` | 费曼讲解评估 | 证据引用反馈 + 缺口类型 | LLM 依赖 |
| Materials `/materials` | 知识库 | 生成/导入/上传、语义检索、收藏、错误标记 | 上传类型/大小校验（10MB） |
| Skill Graph `/skills` | 能力图谱 | xyflow + dagre 分层、从计划播种 | 仅可视化，不做状态源 |
| Insights `/insights` | 认知盲区 | MRI 画像、迁移探针 | 需要足够错误样本才有信号 |
| Export `/export` | 数据主权 | Obsidian git diff 审批、备份 zip、CSV/PDF | git 不在 PATH 时 diff 审批降级 |
| Settings `/settings` | 配置 | Provider CRUD + 测试、用量预算、策略展示、onboarding | Provider URL 校验（web_private 强） |

## 2. 不可协商交互规则

1. **AI 建议必须说明所用证据或声明是假设**——证据化判卷/盲区画像带 provenance。
2. **破坏性操作需确认 + 可恢复声明**——审批卡、导出 commit、删除对话均二次确认。
3. **空状态给一个安全下一步**，而非产品导览——各页 `EmptyState` + 引导。
4. **移动端侧栏是抽屉、键盘打开时操作可达**——AppShell 移动端 drawer + 底部安全区。

## 3. 已落实的护栏（源码级）

- SSE 乱序兜底：epoch 连接代 + seq 单调校验（api.ts）。
- Agent 审批幂等：`transition_run_status` + `_apply_decision` draft→active。
- 附件安全：扩展名白名单 + 大小上限 + content hash 去重。
- Provider URL：web_private 下 SSRF 防护。
- 密码：Argon2id；refresh token 只存 hash。
- 安全响应头：nosniff / frame DENY / referrer same-origin / Permissions-Policy。

## 4. 发布验收矩阵

| 项 | 状态 |
|---|---|
| 空目录按 README 启动 desktop | ✅ |
| web_private 拒绝默认 `CORTEX_AUTH_SECRET` | ✅ |
| 备份/恢复到隔离目录 | ✅ |
| Workspace 数据隔离 | ✅（web_private） |
| Provider URL / 上传类型 / 大小 / 路径安全 | ✅ |
| event→evidence→state→proposal→task 全链路 | ✅ |
| 重复请求 / SSE 重连 / worker 重启 / DB busy | ✅（专项测试） |
| 日志不含 API key / 密码 / 完整用户资料 | ✅ |

> 剩余浏览器视觉检查作为 Web 部署发布门：宽度 375/768/1024/1440、抽屉键盘焦点、无横向溢出。
