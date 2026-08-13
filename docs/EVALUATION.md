# Cortex 评测与回放

> 更新于 2026-08-13。方法论：**先报告确定性基线行为，再谈 LLM 辅助行为**——无 LLM 时全功能可用是 Cortex 的立身之本。

---

## 1. 评测单元 = 证据链

```
输入案例 → LearningEvent → Evidence → State 投影 → 干预/Job → 新证据
```

评测的不是单个接口，而是整条证据链是否完整、状态是否可从证据重放重建。

## 2. 评测工具（backend/scripts/）

| 脚本 | 作用 |
|---|---|
| `evaluate_learning_loop.py` | 打印证据链覆盖率（事件→证据→状态→干预） |
| `evaluate_agent_judges.py` | Agent 质量评估离线评测（plan/research/mri/report consistency） |
| `replay_learning_events.py` | 对捕获事件序列产生稳定 hash，重放一致率可断言 |
| `inject_runtime_faults.py` | 故障注入：超时、非法 JSON、重复投递、worker 重启、SSE 重连、DB busy |
| `validate_worker_replay.py` | Worker 回放校验 |
| `smoke.py` | 冒烟：核心链路健康检查 |
| `seed_demo.py` | 演示数据（幂等，`--clear` 重置） |

## 3. 质量指标

- **判卷质量**：得分点引用校验通过率（`verify_quotes`）、评分一致性（LLM vs 规则）。
- **证据覆盖率**：每次学习动作是否产生事件 + 证据 + 状态投影。
- **干预合理率**：确定性策略（连续 3 错 → transfer_probe 等）是否符合预期。
- **重复副作用率**：幂等键（事件/动作/状态迁移）下重放不产生重复副作用。
- **重放一致率**：同一事件序列重放 → 状态 hash 一致。

## 4. 评测原则

1. **确定性优先**：无 LLM 的规则路径（BKT/模板计划/scry 判卷/规则演化/MRI fallback）必须有测试覆盖。
2. **故障优先**：超时/熔断/解析失败/并发/恢复是重点，不只测 happy path。
3. **回放可断言**：事件序列 hash 化，CI 可对比。
