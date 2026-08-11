# 改造执行 Todo

唯一执行依据：[商业化 Web Beta 实施方案](commercial-web-implementation-plan.md)。按 Milestone 门禁推进，任何 P0/P1 未通过不得上线。

## M0：边界

- [ ] 写 ADR，确认私有单用户 Web Beta 路线。
- [ ] 收紧 Compose/Nginx 网络与 production config。
- [ ] 增加安全 headers、request ID、production 启动/headers 测试。

## M1：可信闭环

- [ ] 建 AssessmentSession，题目接口永不返回答案。
- [ ] 建 event/outbox/idempotency；打通 intervention → task/review → evidence。
- [ ] 建 Today Action 和 Quiz/Task 前端垂直流。
- [ ] 加 API、Vitest、Playwright 闭环测试。

## M2：持久能力

- [ ] 建 Job/JobEvent/CapabilityInvocation 与 worker。
- [ ] 移除进程内 ACTIVE_RUNS 和全局 supervisor 业务控制。
- [ ] 增加重启、超时、取消、重投、预算测试。

## M3：资料与对话

- [ ] 建安全 ingestion/object 生命周期和索引对账。
- [ ] 完成资料详情、来源、删除/恢复和显式聊天附件选择。
- [ ] 加上传与删除 E2E/安全测试。

## M4：产品体验

- [ ] 实现 onboarding、五项导航、目标/计划版本和可验证洞察。
- [ ] 完成真实搜索、聊天输入/取消和 Radix dialogs/drawers。
- [ ] 完成五个视口、键盘、a11y、移动 E2E。

## M5：上线门禁

- [ ] 建 CI、observability、备份恢复、runbook、staging 故障演练。
- [ ] 全部 Go/No-Go 检查通过后才开放私有 Beta。
