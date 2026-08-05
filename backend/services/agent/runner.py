"""Agent 运行器：后台任务 + SSE 事件落库回放（自建）。

- `ACTIVE_RUNS: dict[run_id, asyncio.Task]`——后台任务注册表（dev reload 杀任务可接受）
- `_run_graph`：astream stream_mode=["updates","tasks","custom"] → `_consume_stream`
  写 AgentEvent（DB 即事实源，stream 端点增量回放 + tail 轮询，断连重连/跨重启可回放）
- `resume_run`：`Command(resume=value)` 续跑（interrupt 后从节点起点重跑，副作用不双执行）
- session-per-node：worker/事件写入各自 `AsyncSessionLocal()`，不复用请求 session
"""
import asyncio
import logging

from langgraph.types import Command
from sqlalchemy import select

from core.database import AsyncSessionLocal
from models.agent import AgentEvent, AgentRun
from services.agent.checkpointer import make_checkpointer
from services.agent.common import _is_user_node
from services.agent.graph import build_agent_graph

logger = logging.getLogger(__name__)

# 运行中后台任务：run_id -> asyncio.Task
ACTIVE_RUNS: dict[int, asyncio.Task] = {}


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
            if state_snapshot is not None:
                run.state_snapshot = state_snapshot
            await db.commit()


async def _write_event(run_id: int, event_type: str, payload: dict) -> None:
    async with AsyncSessionLocal() as db:
        db.add(AgentEvent(run_id=run_id, event_type=event_type, payload=payload))
        await db.commit()


async def _consume_stream(graph, inputs, config, run_id: int) -> None:
    """消费 astream 事件 → 写 AgentEvent（DB 即事实源）。

    stream_mode：
    - "tasks"：节点真正开始执行时立即推送 TaskPayload（name+input）→ node_start 实时
    - "updates"：节点完成时推送 {node: output} → node_end
    - "custom"：worker 通过 get_stream_writer() 推送的 worker_progress / token
    """
    started: set[str] = set()
    async for mode, data in graph.astream(
        inputs, config=config, stream_mode=["updates", "tasks", "custom"]
    ):
        if mode == "tasks":
            node_name = data.get("name", "") if isinstance(data, dict) else ""
            if not _is_user_node(node_name):
                continue
            if "input" in data and node_name not in started:
                await _write_event(run_id, "node_start", {"node": node_name})
                started.add(node_name)

        elif mode == "updates":
            if not isinstance(data, dict):
                continue
            for node_name, node_output in data.items():
                if not _is_user_node(node_name):
                    continue
                if node_name not in started:
                    await _write_event(run_id, "node_start", {"node": node_name})
                    started.add(node_name)
                await _write_event(run_id, "node_end", {"node": node_name})

        elif mode == "custom":
            if isinstance(data, dict) and data.get("type") in ("worker_progress", "token"):
                await _write_event(run_id, data["type"], data)


async def _run_graph(
    run_id: int,
    thread_id: str,
    intent: str,
    context: dict,
    llm_client,
    resume_value=None,
) -> None:
    """后台任务主体：build graph（含 checkpoint）→ astream → 判终态 → 更新 run 状态。"""
    try:
        checkpointer = await make_checkpointer()
        graph = build_agent_graph(intent, AsyncSessionLocal, llm_client, checkpointer=checkpointer)
        config = _stream_config(thread_id)

        if resume_value is not None:
            inputs: dict | Command = Command(resume=resume_value)
        else:
            inputs = {
                "intent": intent,
                "context": context,
                "run_id": run_id,
                "round": 0,
                "max_rounds": 1,
            }

        await _consume_stream(graph, inputs, config, run_id)

        snapshot = await graph.aget_state(config)
        next_nodes = getattr(snapshot, "next", None)
        final_result = (
            snapshot.values.get("result") if hasattr(snapshot, "values") else None
        )
        if next_nodes:
            # 图停在 interrupt：写 interrupt 事件（payload 含审批摘要）
            for value in _interrupt_values(snapshot):
                await _write_event(run_id, "interrupt", value)
            await _update_run_status(run_id, "awaiting_approval")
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


def start_run(run_id: int, thread_id: str, intent: str, context: dict, llm_client) -> asyncio.Task:
    """启动后台任务（需在运行中的事件循环内调用，FastAPI async 端点 OK）。"""
    task = asyncio.create_task(
        _run_graph(run_id, thread_id, intent, context, llm_client)
    )
    ACTIVE_RUNS[run_id] = task
    return task


def resume_run(run_id: int, thread_id: str, intent: str, value, llm_client) -> asyncio.Task:
    """续跑被 interrupt 暂停的 run（Command(resume=value)）。"""
    prev = ACTIVE_RUNS.get(run_id)
    if prev is not None and not prev.done():
        prev.cancel()
    task = asyncio.create_task(
        _run_graph(run_id, thread_id, intent, {}, llm_client, resume_value=value)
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
