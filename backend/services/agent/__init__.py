"""Agent 编排子包：把已完成的函数式服务深度升级为多 Agent 编排。

结构：
- common.py      复制自 cr-agent（_sse_event / _is_user_node / extract_json_array）
- state.py       复制自 cr-agent supervisor/state.py（operator.add reducer）
- checkpointer.py 自建（AsyncSqliteSaver 独立 checkpoints.db）
- graph.py       复制自 cr-agent supervisor/graph.py（图装配 + fan-out + 熔断）
- plan_gate.py   自建（interrupt + _apply_decision 幂等守卫）
- runner.py      自建（后台任务 + SSE 消费写 AgentEvent）
- workers/       worker 外壳（pattern_miner/meta_coach/mastery_judge/planner/researcher/vault/stats）
"""
