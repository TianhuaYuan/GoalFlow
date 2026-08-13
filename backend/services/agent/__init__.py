"""Agent 编排子包：把函数式服务组织为多 Agent 编排。

结构：
- common.py      _sse_event / _is_user_node / extract_json_array
- state.py       operator.add reducer 模式
- checkpointer.py  AsyncSqliteSaver 独立 checkpoints.db
- graph.py       图装配 + fan-out + 熔断
- plan_gate.py   interrupt + _apply_decision 幂等守卫
- runner.py      后台任务 + SSE 消费写 AgentEvent
- workers/       worker 外壳（pattern_miner/meta_coach/mastery_judge/planner/researcher/vault/stats）
"""
