# Cortex 测试报告

> 重写于 2026-08-13，数字基于当前 `backend/tests/` 实测。旧版「186 passed」为上一轮数据，当前为 **187 用例 / 38 测试文件**。

---

## 1. 结论

核心业务链路（计划生成 → 审批 → 任务、自测判卷 → 掌握度、模拟面试 → 证据、Agent 编排 → SSE 回放 → 审批续跑）统一回归通过。前端 typecheck / build / vitest 通过。

> 「通过」限定于当前本地环境、已配置 Provider 与测试数据。

---

## 2. 后端自动化测试

- **187 用例 / 38 个测试文件**（`tests/`，不含 conftest/fakes），`pytest` 全绿。
- 覆盖矩阵（按用例数 Top 10）：

| 测试文件 | 用例数 | 覆盖点 |
|---|---|---|
| test_quiz_grader.py | 21 | 证据化判卷：得分点、verify_quotes、规则降级、scry 归一化、近误判定 |
| test_conversation_compressor.py | 21 | 15/15/70 预算、cannonball、原子 turn 切分、token 估值 |
| test_conversations.py | 13 | 会话 CRUD、附件、压缩 |
| test_agent_workers.py | 11 | Worker 超时/异常降级、progress 事件 |
| test_revision.py | 10 | FSRS 复习、4 级评分、重排 |
| test_plans.py | 10 | 计划生成、模板降级、审批、diff |
| test_bkt.py | 10 | BKT 贝叶斯更新、退化输入防 NaN |
| test_llm.py | 8 | LLM 抽象、provider 解析、熔断、重试 |
| test_mri.py | 6 | 7 类缺口分类、跨概念聚类 |
| test_evolution.py | 6 | Reflexion、画像升级/降级 |

- 其余覆盖：agent_runner（lease/恢复）、agent_contracts、agent_workflow、agent_resume、agent_roles、agent_judges、agent_offline_eval、agent_replay、agent_races、agent_leases、agent_approve、agent_quality、agent_idempotency、adaptive_loop、knowledge_map、learning_events、learning_loop、learning_policy、mastery_advanced、materials、onboarding、transfer、usage、export、health、seed_demo、config、mri、feynman。

**故障与可靠性专项测试**：Agent 超时降级、LLM 熔断、非法 JSON 解析回退、审批并发、lease 竞态、stale 恢复、重复事件幂等、DB busy。

---

## 3. 前端验证

- **typecheck / build 通过**（`tsc -b` 严格模式：noUnusedLocals/noUnusedParameters）。
- **vitest**：1 个组件测试文件（ProductPrimitives）。
- 构建产物：Vite code-splitting，已知非阻断项为 ~533KB 共享 chunk。

---

## 4. 评测与回放

- `scripts/evaluate_learning_loop.py`：打印证据链覆盖率（事件→证据→状态→干预）。
- `scripts/replay_learning_events.py`：对捕获事件序列产生稳定 hash，重放一致率可断言。
- `scripts/evaluate_agent_judges.py`：Agent 质量评估离线评测。
- `scripts/inject_runtime_faults.py`：超时、非法 JSON、重复投递、worker 重启、SSE 重连、DB busy 故障注入。
- `scripts/validate_worker_replay.py`：Worker 回放校验。

---

## 5. 已知非阻断项

- pyright/ruff 对历史代码有类型/未使用导入告警，待清理。
- 真实 Provider 判卷延迟取决于网络；无 Provider 时全链路降级到规则/模板（可演示）。
- 前端仅 1 个组件测试，页面级 E2E 未纳入仓库（浏览器验证在本地手动执行）。

---

## 6. 运行方式

```bash
cd backend
uv run pytest                       # 全量 187 用例
uv run pytest tests/test_bkt.py -v  # 单文件
uv run python scripts/smoke.py      # 冒烟
uv run python scripts/seed_demo.py  # 演示数据
```

> Windows GBK 控制台：`PYTHONIOENCODING=utf-8` 前缀。
