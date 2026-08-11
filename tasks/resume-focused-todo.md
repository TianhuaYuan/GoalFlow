# Cortex 最终产品执行清单

唯一执行依据：[`../docs/superpowers/plans/2026-08-11-cortex-final-product.md`](../docs/superpowers/plans/2026-08-11-cortex-final-product.md)。旧计划保留作审计记录，不再驱动实现。

## 里程碑

- [ ] M0：冻结产品契约、架构 ADR、演示链路
- [ ] M1：Alembic、身份认证、Workspace 数据边界
- [ ] M2：LearningEvent、Evidence、State、Policy、Intervention 闭环
- [ ] M3：可信 Assessment 与三轮自适应 Interview
- [ ] M4：Durable Capability Runtime 与现有 Worker 迁移
- [ ] M5：Chat/Roadmap/Feynman/FSRS/Materials/Export/Policy 全量接入闭环
- [ ] M6：保留全部页面并完成产品级前端状态、响应式和可访问性
- [ ] M7：密钥、SSRF、上传、认证、Compose、备份恢复与 Runbook
- [ ] M8：40+ 案例评测集、Replay、故障注入和可观测性
- [ ] M9：最后统一运行 Backend、Frontend、Playwright、a11y、评测与 Compose 测试
- [ ] M10：README、架构、评测报告、简历材料、最终单次 commit

## 固定约束

- 不删除现有功能和页面，只调整入口层级与投入时间。
- 新业务不得以 Supervisor-Worker 为主控制链路。
- M0-M8 不执行全量测试，M9 统一测试并修复。
- 全部完成后只创建一个 commit，不 push，不添加 Co-authored-by。
- 不 stage `.runtime-logs/` 和 `frontend/tsconfig.app.tsbuildinfo`。
