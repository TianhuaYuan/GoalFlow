"""Agent 编排共享状态（数据总线）。

复制自 cr-agent supervisor/state.py 的 reducer 模式：
- `worker_results` / `errors` 用 `Annotated[list, operator.add]`——多 worker 并发分支
  各自返回结果片段，LangGraph 用 add reducer 拼成完整列表，节点不关心"别人的结果"
- state 只放 JSON 安全数据；`db`/`llm_client` 靠闭包捕获（worker 构造时传入），
  绝不放进 state（checkpoint 需 msgpack 可序列化）
"""
from typing import Annotated, TypedDict

import operator


class AgentState(TypedDict):
    intent: str
    context: dict
    run_id: int
    # 多 worker 并发写入，operator.add 把各自结果拼起来
    worker_results: Annotated[list, operator.add]
    # 降级/异常记录（add reducer，防并发写覆盖）
    errors: Annotated[list, operator.add]
    result: dict
    decision: dict
    quality: dict
    evaluations: Annotated[list, operator.add]
    round: int
    max_rounds: int
