"""StateGraph 装配（复制自 cr-agent supervisor/graph.py，按 intent 静态装配）。

图结构：START → 各 worker 并行 fan-out（LangGraph 自动并发兄弟节点）→ aggregate
→（可选 plan_gate 打断）→ END。

与 cr-agent 的差异：
- 去掉 decompose 动态路由——worker 集合由 INTENT_PLAN 静态决定（intent → workers）
- 保留 `_trace_node` / `_make_worker_node` / `operator.add` 累加模式
- aggregate 按 intent 组装 result（确定性聚合）
"""
import functools
import logging
import time

from langgraph.graph import END, START, StateGraph

from services.agent.plan_gate import _make_plan_gate_node
from services.agent.state import AgentState
from services.agent.contracts import ROLE_OUTPUT_SCHEMAS, WorkerResult
from services.agent.workers.registry import INTENT_PLAN, WORKERS
from services.agent.workflow import get_workflow_spec
from services.agent.quality import (
    evaluate_mri_evidence,
    evaluate_plan_quality,
    evaluate_report_consistency,
    evaluate_research_quality,
)
from services.learning.capabilities import CAPABILITY_BY_ROLE, sanitize_worker_context

logger = logging.getLogger(__name__)


def _trace_node(name: str, fn):
    """给节点函数包一层耗时日志（简化自 cr-agent _trace_node，去掉 tracing 依赖）。"""
    @functools.wraps(fn)
    async def wrapped(state):
        start = time.perf_counter()
        try:
            result = await fn(state)
            logger.debug("node %s done in %.0fms", name, (time.perf_counter() - start) * 1000.0)
            return result
        except Exception as exc:
            logger.warning("node %s failed: %s", name, exc)
            raise

    return wrapped


def _make_worker_node(worker):
    """把 Worker 实例包装成 LangGraph 节点。

    worker.run 返回 {ok/output/error/degraded/events}，加 worker 标识进
    worker_results（operator.add 累加，不覆盖其他 worker 的结果）；
    降级/异常 → errors（add reducer）。
    """

    async def _node(state: dict) -> dict:
        context = sanitize_worker_context(state.get("intent", ""), state.get("context") or {})
        context.setdefault("_run_id", state.get("run_id"))
        context.setdefault("_intent", state.get("intent"))
        context.setdefault("_upstream_results", state.get("worker_results") or [])
        requested_tools = set(context.get("allowed_tools") or [])
        capability_name = CAPABILITY_BY_ROLE.get(worker.role, worker.role)
        if requested_tools and not ({worker.role, capability_name} & requested_tools):
            result = WorkerResult.failure(
                worker.role,
                error={
                    "code": "tool_not_allowed",
                    "message": f"Worker {worker.role} is not allowed by the run tool policy",
                    "category": "policy",
                    "retryable": False,
                },
                caused_by=state.get("intent"),
            )
            return {
                "worker_results": [result.model_dump(mode="json")],
                "errors": [result.error.model_dump()],
            }
        result = await worker.run_typed(
            context, caused_by=state.get("intent")
        )
        if result.status == "succeeded":
            output_schema = ROLE_OUTPUT_SCHEMAS.get(worker.role)
            if output_schema is not None:
                try:
                    result.output = output_schema.model_validate(result.output).model_dump(mode="json")
                except Exception as exc:  # noqa: BLE001
                    result = WorkerResult.failure(
                        worker.role,
                        error={
                            "code": "invalid_worker_output",
                            "message": str(exc),
                            "category": "validation",
                            "retryable": False,
                        },
                        events=result.events,
                        caused_by=result.caused_by,
                    )
        node_result: dict = {"worker_results": [result.model_dump(mode="json")]}
        if not result.get("ok"):
            node_result["errors"] = [
                {"role": worker.role, "message": result.get("error") or "degraded"}
            ]
        return node_result

    _node.__name__ = f"worker_{worker.role}"
    return _node


def _assemble(intent: str, by_worker: dict) -> dict:
    """按 intent 确定性聚合 worker 输出 → result。"""
    out = lambda role: (by_worker.get(role) or {}).get("output") or {}  # noqa: E731
    if intent == "plan_generate":
        return {"plan": out("planner"), "research": out("researcher")}
    if intent == "mri":
        o = out("pattern_miner")
        return {"profiles": o.get("profiles", []), "count": o.get("count", 0)}
    if intent == "weekly_report":
        return {
            "stats": out("stats"),
            "policy": out("meta_coach"),
            "blindspots": out("pattern_miner").get("profiles", []),
            "regrades": out("mastery_judge").get("regrades", []),
        }
    if intent == "obsidian_export":
        o = out("vault")
        return {
            "vault_path": o.get("vault_path"),
            "count": o.get("count", 0),
            "tier": o.get("tier"),
        }
    return {"workers": {k: v.get("output") for k, v in by_worker.items()}}


def _make_aggregate_node(intent: str):
    """aggregate 节点：读 worker_results（add reducer 已拼好）→ 按 intent 组装。"""
    async def _aggregate(state: dict) -> dict:
        entries = state.get("worker_results") or []
        by_worker: dict = {}
        for e in entries:
            try:
                result = WorkerResult.model_validate(e)
            except Exception as exc:  # noqa: BLE001
                logger.warning("invalid worker result ignored: %s", exc)
                continue
            if result.worker:
                by_worker[result.worker] = result.model_dump(mode="json")
        return {"result": _assemble(intent, by_worker)}

    _aggregate.__name__ = "aggregate"
    return _aggregate


async def _research_quality_gate(state: dict) -> dict:
    return {"quality": evaluate_research_quality(state), "round": (state.get("round") or 0) + 1}


def _route_research_quality(state: dict) -> str:
    decision = (state.get("quality") or {}).get("decision")
    return "retry" if decision == "retry" else "continue"


def _make_evaluation_node(evaluator):
    async def _evaluate(state: dict) -> dict:
        evaluation = evaluator(state)
        result = dict(state.get("result") or {})
        result["evaluation"] = evaluation
        return {"evaluations": [evaluation], "result": result}

    return _evaluate


def build_agent_graph(intent: str, db_factory, llm_client, checkpointer=None):
    """按 intent 装配并编译图。

    Args:
        intent: INTENT_PLAN 的 key（plan_generate / mri / weekly_report / obsidian_export）
        db_factory: 会话工厂（session-per-node，闭包捕获）
        llm_client: LLMClient | None（None 走确定性内核）
        checkpointer: AsyncSqliteSaver（HIL 必需；None 时 graph 无持久化）
    """
    if intent not in INTENT_PLAN:
        raise KeyError(f"未知 intent: {intent}")
    spec = INTENT_PLAN[intent]
    workflow = get_workflow_spec(intent)

    g = StateGraph(AgentState)
    for role in spec["workers"]:
        worker = WORKERS[role](llm_client, db_factory)
        g.add_node(
            f"worker_{role}",
            _trace_node(f"worker_{role}", _make_worker_node(worker)),
        )
    g.add_node("aggregate", _trace_node("aggregate", _make_aggregate_node(intent)))

    if intent == "plan_generate":
        # Research output is an explicit upstream dependency of planning.
        g.add_edge(START, "worker_researcher")
        g.add_node("research_quality_gate", _trace_node("research_quality_gate", _research_quality_gate))
        g.add_edge("worker_researcher", "research_quality_gate")
        g.add_conditional_edges(
            "research_quality_gate",
            _route_research_quality,
            {"retry": "worker_researcher", "continue": "worker_planner"},
        )
        g.add_edge("worker_planner", "aggregate")
        if not workflow.can_transition("researcher", "planner"):
            raise ValueError("plan_generate workflow missing researcher → planner transition")
    else:
        # Other intents retain parallel fan-out where workers are independent.
        for role in spec["workers"]:
            g.add_edge(START, f"worker_{role}")
            g.add_edge(f"worker_{role}", "aggregate")

    if spec.get("gate"):
        g.add_node(
            "plan_judge",
            _trace_node("plan_judge", _make_evaluation_node(evaluate_plan_quality)),
        )
        g.add_edge("aggregate", "plan_judge")
        g.add_node(
            "plan_gate",
            _trace_node("plan_gate", _make_plan_gate_node(db_factory)),
        )
        g.add_edge("plan_judge", "plan_gate")
        g.add_edge("plan_gate", END)
    elif intent == "mri":
        g.add_node(
            "evidence_judge",
            _trace_node("evidence_judge", _make_evaluation_node(evaluate_mri_evidence)),
        )
        g.add_edge("aggregate", "evidence_judge")
        g.add_edge("evidence_judge", END)
    elif intent == "weekly_report":
        g.add_node(
            "report_consistency_judge",
            _trace_node(
                "report_consistency_judge",
                _make_evaluation_node(evaluate_report_consistency),
            ),
        )
        g.add_edge("aggregate", "report_consistency_judge")
        g.add_edge("report_consistency_judge", END)
    else:
        g.add_edge("aggregate", END)

    return g.compile(checkpointer=checkpointer)
