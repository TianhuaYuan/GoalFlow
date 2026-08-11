"""Agent 运行器：后台任务 + SSE 事件落库回放（自建）。

- `ACTIVE_RUNS: dict[run_id, asyncio.Task]`——后台任务注册表（dev reload 杀任务可接受）
- `_run_graph`：astream stream_mode=["updates","tasks","custom"] → `_consume_stream`
  写 AgentEvent（DB 即事实源，stream 端点增量回放 + tail 轮询，断连重连/跨重启可回放）
- `resume_run`：`Command(resume=value)` 续跑（interrupt 后从节点起点重跑，副作用不双执行）
- session-per-node：worker/事件写入各自 `AsyncSessionLocal()`，不复用请求 session
"""
import asyncio
import logging
from datetime import datetime, timedelta
from uuid import uuid4

from langgraph.types import Command
from sqlalchemy import select, update

from core.database import AsyncSessionLocal
from models.agent import AgentEvent, AgentRun
from services.agent.checkpointer import make_checkpointer
from services.agent.common import _is_user_node
from services.agent.graph import build_agent_graph
from services.llm.usage import record_usage

logger = logging.getLogger(__name__)

# 运行中后台任务：run_id -> asyncio.Task
ACTIVE_RUNS: dict[int, asyncio.Task] = {}
LEASE_SECONDS = 60


def _stream_config(thread_id: str) -> dict:
    return {"configurable": {"thread_id": thread_id}}


def _interrupt_values(snapshot) -> list:
    """从 state snapshot 提取 interrupt 值（兼容 snapshot.tasks[].interrupts 与 __interrupt__）。"""
    values: list = []
    for task in getattr(snapshot, "tasks", []) or []:
        for intr in getattr(task, "interrupts", []) or []:
            v = getattr(intr, "value", None)
            if v is not None:
                values.append(v)
    if not values:
        raw = snapshot.values.get("__interrupt__") if hasattr(snapshot, "values") else None
        if raw:
            for intr in raw:
                v = getattr(intr, "value", None)
                if v is not None:
                    values.append(v)
    return values


async def _update_run_status(run_id: int, status: str, state_snapshot: dict | None = None) -> None:
    async with AsyncSessionLocal() as db:
        run = await db.get(AgentRun, run_id)
        if run is not None:
            run.status = status
            if status in {"done", "failed", "cancelled", "awaiting_approval", "recoverable"}:
                run.owner_id = None
                run.lease_until = None
            if state_snapshot is not None:
                run.state_snapshot = state_snapshot
            await db.commit()


async def _claim_run(run_id: int, owner_id: str) -> bool:
    now = datetime.utcnow()
    async with AsyncSessionLocal() as db:
        result = await db.execute(
            update(AgentRun)
            .where(
                AgentRun.id == run_id,
                AgentRun.status.in_(["created", "running"]),
                (AgentRun.lease_until.is_(None) | (AgentRun.lease_until < now)),
            )
            .values(
                owner_id=owner_id,
                lease_until=now + timedelta(seconds=LEASE_SECONDS),
                heartbeat_at=now,
                attempt=AgentRun.attempt + 1,
            )
        )
        await db.commit()
        return result.rowcount == 1


async def transition_run_status(
    run_id: int, expected_statuses: tuple[str, ...], new_status: str
) -> bool:
    """Atomically transition a run; protects approve/resume races."""
    async with AsyncSessionLocal() as db:
        result = await db.execute(
            update(AgentRun)
            .where(AgentRun.id == run_id, AgentRun.status.in_(expected_statuses))
            .values(
                status=new_status,
                owner_id=None,
                lease_until=None,
            )
        )
        await db.commit()
        return result.rowcount == 1


async def _heartbeat(run_id: int, owner_id: str) -> None:
    now = datetime.utcnow()
    async with AsyncSessionLocal() as db:
        await db.execute(
            update(AgentRun)
            .where(AgentRun.id == run_id, AgentRun.owner_id == owner_id)
            .values(heartbeat_at=now, lease_until=now + timedelta(seconds=LEASE_SECONDS))
        )
        await db.commit()


async def recover_stale_runs() -> int:
    """Mark expired in-flight runs recoverable; caller may resume them safely."""
    now = datetime.utcnow()
    async with AsyncSessionLocal() as db:
        result = await db.execute(
            update(AgentRun)
            .where(
                AgentRun.status == "running",
                AgentRun.lease_until.is_not(None),
                AgentRun.lease_until < now,
            )
            .values(status="recoverable", owner_id=None, lease_until=None)
        )
        await db.commit()
        return result.rowcount or 0


async def _write_event(
    run_id: int,
    event_type: str,
    payload: dict,
    *,
    parent_event_id: str | None = None,
    cause_by: str | None = None,
    idempotency_key: str | None = None,
    attempt: int = 1,
    latency_ms: int = 0,
    prompt_tokens: int = 0,
    completion_tokens: int = 0,
) -> str:
    event_id = f"evt-{uuid4().hex}"
    enriched = {
        **payload,
        "event_id": event_id,
        "schema_version": "1",
        **({"parent_event_id": parent_event_id} if parent_event_id else {}),
        **({"cause_by": cause_by} if cause_by else {}),
        "attempt": attempt,
        "latency_ms": latency_ms,
        "prompt_tokens": prompt_tokens,
        "completion_tokens": completion_tokens,
    }
    async with AsyncSessionLocal() as db:
        db.add(
            AgentEvent(
                run_id=run_id,
                event_type=event_type,
                payload=enriched,
                event_id=event_id,
                parent_event_id=parent_event_id,
                cause_by=cause_by,
                schema_version="1",
                idempotency_key=idempotency_key or f"run-{run_id}:{event_type}:{event_id}",
                attempt=attempt,
                latency_ms=latency_ms,
                prompt_tokens=prompt_tokens,
                completion_tokens=completion_tokens,
            )
        )
        await db.commit()
    return event_id


async def _consume_stream(graph, inputs, config, run_id: int, owner_id: str) -> None:
    """消费 astream 事件 → 写 AgentEvent（DB 即事实源）。

    stream_mode：
    - "tasks"：节点真正开始执行时立即推送 TaskPayload（name+input）→ node_start 实时
    - "updates"：节点完成时推送 {node: output} → node_end
    - "custom"：worker 通过 get_stream_writer() 推送的 worker_progress / token
    """
    started: set[str] = set()
    parent_events: dict[str, str] = {}
    async for mode, data in graph.astream(
        inputs, config=config, stream_mode=["updates", "tasks", "custom"]
    ):
        await _heartbeat(run_id, owner_id)
        if mode == "tasks":
            node_name = data.get("name", "") if isinstance(data, dict) else ""
            if not _is_user_node(node_name):
                continue
            if "input" in data and node_name not in started:
                event_id = await _write_event(run_id, "node_start", {"node": node_name}, cause_by=node_name)
                parent_events[node_name] = event_id
                started.add(node_name)

        elif mode == "updates":
            if not isinstance(data, dict):
                continue
            for node_name, node_output in data.items():
                if not _is_user_node(node_name):
                    continue
                if node_name not in started:
                    event_id = await _write_event(run_id, "node_start", {"node": node_name}, cause_by=node_name)
                    parent_events[node_name] = event_id
                    started.add(node_name)
                event_payload = {"node": node_name}
                metrics = {}
                if isinstance(node_output, dict):
                    results = node_output.get("worker_results") or []
                    if results:
                        worker_result = results[-1] or {}
                        if worker_result.get("status"):
                            event_payload["worker_status"] = worker_result["status"]
                        usage = worker_result.get("token_usage") or {}
                        metrics = {
                            "latency_ms": worker_result.get("latency_ms") or 0,
                            "prompt_tokens": usage.get("prompt_tokens") or 0,
                            "completion_tokens": usage.get("completion_tokens") or 0,
                        }
                    result = node_output.get("result") or {}
                    evaluation = result.get("evaluation") if isinstance(result, dict) else None
                    if isinstance(evaluation, dict):
                        event_payload["evaluation"] = evaluation
                await _write_event(
                    run_id,
                    "node_end",
                    event_payload,
                    parent_event_id=parent_events.get(node_name),
                    cause_by=node_name,
                    **metrics,
                )

        elif mode == "custom":
            if isinstance(data, dict) and data.get("type") in ("worker_progress", "token"):
                role = data.get("role")
                node_name = f"worker_{role}" if role else None
                await _write_event(
                    run_id,
                    data["type"],
                    data,
                    parent_event_id=parent_events.get(node_name) if node_name else None,
                    cause_by=node_name,
                )


async def _run_graph(
    run_id: int,
    thread_id: str,
    intent: str,
    context: dict,
    llm_client,
    resume_value=None,
    owner_id: str | None = None,
    workspace_id: int = 1,
) -> None:
    """后台任务主体：build graph（含 checkpoint）→ astream → 判终态 → 更新 run 状态。"""
    from core.actor import current_workspace_id, set_workspace
    workspace_token = set_workspace(workspace_id)
    try:
        owner_id = owner_id or f"runner-{uuid4().hex[:16]}"
        if not await _claim_run(run_id, owner_id):
            logger.info("run %s claim skipped; another owner may be active", run_id)
            return
        checkpointer = await make_checkpointer()
        graph = build_agent_graph(intent, AsyncSessionLocal, llm_client, checkpointer=checkpointer)
        config = _stream_config(thread_id)
        usage_before = getattr(llm_client, "usage_totals", None)
        before_prompt = getattr(usage_before, "prompt_tokens", 0) if usage_before else 0
        before_completion = getattr(usage_before, "completion_tokens", 0) if usage_before else 0

        if resume_value is not None:
            checkpoint_state = await graph.aget_state(config)
            if not context:
                context = (getattr(checkpoint_state, "values", {}) or {}).get("context") or {}
            inputs: dict | Command = Command(resume=resume_value)
        else:
            inputs = {
                "intent": intent,
                "context": context,
                "run_id": run_id,
                "round": 0,
                "max_rounds": 1,
            }

        await _consume_stream(graph, inputs, config, run_id, owner_id)

        snapshot = await graph.aget_state(config)
        next_nodes = getattr(snapshot, "next", None)
        final_result = (
            snapshot.values.get("result") if hasattr(snapshot, "values") else None
        )
        usage_after = getattr(llm_client, "usage_totals", None)
        prompt_tokens = max(
            0,
            (getattr(usage_after, "prompt_tokens", 0) if usage_after else 0) - before_prompt,
        )
        completion_tokens = max(
            0,
            (getattr(usage_after, "completion_tokens", 0) if usage_after else 0)
            - before_completion,
        )
        if prompt_tokens or completion_tokens:
            await _write_event(
                run_id,
                "usage",
                {"prompt_tokens": prompt_tokens, "completion_tokens": completion_tokens},
                prompt_tokens=prompt_tokens,
                completion_tokens=completion_tokens,
                cause_by="runtime",
            )
            async with AsyncSessionLocal() as usage_db:
                await record_usage(
                    usage_db,
                    feature=f"Agent:{intent}",
                    provider="agent",
                    model=getattr(llm_client, "model", ""),
                    prompt_tokens=prompt_tokens,
                    completion_tokens=completion_tokens,
                    request_id=f"agent:{run_id}:{owner_id}",
                )
        run_meta = {
            "intent": intent,
            "context": {
                key: value
                for key, value in (context or {}).items()
                if key
                in {"target_id", "topic", "tier", "duration_days", "allowed_tools", "budget_tokens"}
            },
            "usage": {"prompt_tokens": prompt_tokens, "completion_tokens": completion_tokens},
            "memory": [
                {
                    "worker": item.get("worker"),
                    "status": item.get("status"),
                    "latency_ms": item.get("latency_ms", 0),
                    "has_output": item.get("output") is not None,
                }
                for item in (snapshot.values.get("worker_results") or [])
                if isinstance(item, dict)
            ],
        }
        if isinstance(final_result, dict):
            final_result = {**final_result, "_meta": run_meta}
        else:
            final_result = {"value": final_result, "_meta": run_meta}
        if next_nodes:
            # 图停在 interrupt：写 interrupt 事件（payload 含审批摘要）
            for value in _interrupt_values(snapshot):
                await _write_event(run_id, "interrupt", value)
            await _update_run_status(run_id, "awaiting_approval", state_snapshot=final_result)
        else:
            await _update_run_status(run_id, "done", state_snapshot=final_result)

    except asyncio.CancelledError:
        logger.info("run %s cancelled", run_id)
        await _update_run_status(run_id, "cancelled")
        raise
    except Exception as exc:  # noqa: BLE001
        logger.error("run %s failed: %s", run_id, exc, exc_info=True)
        await _write_event(run_id, "error", {"detail": str(exc)})
        await _update_run_status(run_id, "failed")
    finally:
        current_workspace_id.reset(workspace_token)


def start_run(run_id: int, thread_id: str, intent: str, context: dict, llm_client, workspace_id: int = 1) -> asyncio.Task:
    """启动后台任务（需在运行中的事件循环内调用，FastAPI async 端点 OK）。"""
    owner_id = f"runner-{uuid4().hex[:16]}"
    task = asyncio.create_task(
        _run_graph(run_id, thread_id, intent, context, llm_client, owner_id=owner_id, workspace_id=workspace_id)
    )
    ACTIVE_RUNS[run_id] = task
    return task


def resume_run(run_id: int, thread_id: str, intent: str, value, llm_client, workspace_id: int = 1) -> asyncio.Task:
    """续跑被 interrupt 暂停的 run（Command(resume=value)）。"""
    prev = ACTIVE_RUNS.get(run_id)
    if prev is not None and not prev.done():
        prev.cancel()
    owner_id = f"runner-{uuid4().hex[:16]}"
    task = asyncio.create_task(
        _run_graph(run_id, thread_id, intent, {}, llm_client, resume_value=value, owner_id=owner_id, workspace_id=workspace_id)
    )
    ACTIVE_RUNS[run_id] = task
    return task


def cancel_run(run_id: int) -> None:
    """取消运行中任务；paused（awaiting_approval）无活动任务时直接置 cancelled。"""
    task = ACTIVE_RUNS.get(run_id)
    if task is not None and not task.done():
        task.cancel()
        return
    # 无活动任务（可能已暂停等审批）→ 直接标记
    asyncio.get_running_loop().create_task(_update_run_status(run_id, "cancelled"))
