"""Agent 编排路由：启动 / SSE 流式回放 / resume / approve / cancel / 历史。

事件来源：DB 即事实源（agent_events 表）。stream 端点增量回放 + tail 轮询
（~300ms 重查，~15s keepalive），断连重连用 `?after=<event_id>` 补齐、跨重启可回放。
"""
from __future__ import annotations

import asyncio
import logging
import time
from uuid import uuid4

from fastapi import APIRouter, Depends, Request
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from core.database import AsyncSessionLocal, get_db
from core.exceptions import AppError, NotFoundError
from models.agent import AgentEvent, AgentRun
from schemas.agent import AgentRunRequest, ApproveRequest, ResumeRequest
from services.agent.common import _sse_event
from services.agent.runner import cancel_run, resume_run, start_run, transition_run_status
from services.agent.workers.registry import INTENT_PLAN
from services.llm.client import get_llm_client

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/agent")

# 终态：stream 端点到这些状态即结束
_TERMINAL_STATUSES = {"done", "failed", "cancelled"}


def _run_to_dict(run: AgentRun) -> dict:
    return {
        "id": run.id,
        "thread_id": run.thread_id,
        "intent": run.intent,
        "status": run.status,
        "state_snapshot": run.state_snapshot,
        "owner_id": run.owner_id,
        "lease_until": run.lease_until.isoformat() if run.lease_until else None,
        "heartbeat_at": run.heartbeat_at.isoformat() if run.heartbeat_at else None,
        "attempt": run.attempt,
        "created_at": run.created_at.isoformat() if run.created_at else None,
        "updated_at": run.updated_at.isoformat() if run.updated_at else None,
    }


@router.post("/run", status_code=201)
async def create_run(body: AgentRunRequest, request: Request, db: AsyncSession = Depends(get_db)):
    """启动一个 Agent 编排任务（后台执行，立即返回 run_id）。"""
    if body.intent not in INTENT_PLAN:
        raise AppError(f"未知 intent: {body.intent}", status_code=400, error_code="unknown_intent")

    llm_client = await get_llm_client(db)

    run = AgentRun(thread_id="", intent=body.intent, status="running")
    db.add(run)
    await db.flush()  # 拿到 run.id 再构造唯一 thread_id（uuid 后缀防测试/并发串扰）
    run.thread_id = f"run-{run.id}-{uuid4().hex[:8]}"
    await db.commit()
    await db.refresh(run)

    actor = getattr(request.state, "actor", None)
    start_run(run.id, run.thread_id, body.intent, body.context, llm_client, actor.workspace_id if actor else 1)
    return {
        "run_id": run.id,
        "thread_id": run.thread_id,
        "intent": body.intent,
        "status": "running",
    }


@router.get("/stream/{run_id}")
async def stream_run(run_id: int, after: int = 0):
    """SSE 流式：DB 增量回放（after=<event_id>）+ tail 轮询 + keepalive。

    事件：node_start/node_end/worker_progress/token/interrupt/run_status/complete/error
    """
    async def event_stream():
        last_id = after
        last_status: str | None = None
        last_sent = time.time()

        async def read_run() -> AgentRun | None:
            async with AsyncSessionLocal() as stream_db:
                run = await stream_db.get(AgentRun, run_id)
                if run is not None:
                    await stream_db.refresh(run)
                return run

        async def read_events(after_id: int) -> list[AgentEvent]:
            async with AsyncSessionLocal() as stream_db:
                result = await stream_db.execute(
                    select(AgentEvent)
                    .where(AgentEvent.run_id == run_id, AgentEvent.id > after_id)
                    .order_by(AgentEvent.id)
                )
                return list(result.scalars())

        run = await read_run()
        if run is None:
            yield _sse_event("error", {"detail": "run 不存在"})
            return
        # SQLite 下 SSE 会持续保持连接；若读事务不及时结束，会阻塞后台
        # runner 更新 lease/status，最终表现为 database is locked。
        yield _sse_event("run_status", {"run_id": run.id, "status": run.status, "thread_id": run.thread_id})
        last_status = run.status

        # 先回放存量事件（含重连补发：node_start/node_end/worker_progress/token/interrupt）
        events = await read_events(last_id)
        for event in events:
            yield _sse_event(event.event_type, {**event.payload, "event_seq": event.id})
            last_id = event.id
            last_sent = time.time()

        # 已终态（或重连时已完成）→ 补发 complete 后结束
        if last_status in _TERMINAL_STATUSES:
            yield _sse_event("complete", {"run_id": run_id, "status": last_status})
            return

        while True:
            events = await read_events(last_id)
            for event in events:
                yield _sse_event(event.event_type, {**event.payload, "event_seq": event.id})
                last_id = event.id
                last_sent = time.time()

            run = await read_run()
            status = run.status if run is not None else "unknown"
            if status != last_status:
                yield _sse_event(
                    "run_status",
                    {"run_id": run_id, "status": status, "thread_id": run.thread_id if run else None},
                )
                last_status = status
                last_sent = time.time()
                if status in _TERMINAL_STATUSES:
                    yield _sse_event("complete", {"run_id": run_id, "status": status})
                    return

            if time.time() - last_sent >= 15:
                yield ": keepalive\n\n"
                last_sent = time.time()
            await asyncio.sleep(0.3)

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.post("/runs/{run_id}/resume")
async def resume(run_id: int, body: ResumeRequest, request: Request, db: AsyncSession = Depends(get_db)):
    """续跑被 interrupt 暂停的 run（通用 resume，value 原样交给 interrupt 返回处）。"""
    run = await db.get(AgentRun, run_id)
    if run is None:
        raise NotFoundError("运行不存在")
    if run.status not in ("awaiting_approval", "recoverable"):
        raise AppError("该运行不可恢复", status_code=400, error_code="not_resumable")

    llm_client = await get_llm_client(db)
    if not await transition_run_status(run.id, ("awaiting_approval", "recoverable"), "running"):
        raise AppError("该运行已被其他请求恢复", status_code=409, error_code="resume_conflict")
    actor = getattr(request.state, "actor", None)
    resume_run(run.id, run.thread_id, run.intent, body.value, llm_client, actor.workspace_id if actor else 1)
    return {"ok": True, "run_id": run.id, "status": "running"}


@router.post("/runs/{run_id}/approve")
async def approve(run_id: int, body: ApproveRequest, request: Request, db: AsyncSession = Depends(get_db)):
    """审批 plan_gate 的 interrupt（对齐 /plans/{id}/approve 的 draft→active 语义）。"""
    run = await db.get(AgentRun, run_id)
    if run is None:
        raise NotFoundError("运行不存在")
    if run.status != "awaiting_approval":
        raise AppError("该运行不在等待审批状态", status_code=400, error_code="not_awaiting_approval")

    llm_client = await get_llm_client(db)
    if not await transition_run_status(run.id, ("awaiting_approval",), "running"):
        raise AppError("该审批已被其他请求处理", status_code=409, error_code="approval_conflict")
    actor = getattr(request.state, "actor", None)
    resume_run(run.id, run.thread_id, run.intent, {"approved": body.approved, "note": body.note}, llm_client, actor.workspace_id if actor else 1)
    return {"ok": True, "run_id": run.id, "status": "running", "approved": body.approved}


@router.post("/runs/{run_id}/cancel")
async def cancel(run_id: int, db: AsyncSession = Depends(get_db)):
    """取消运行（运行中任务 cancel；暂停待审批的直接置 cancelled）。"""
    run = await db.get(AgentRun, run_id)
    if run is None:
        raise NotFoundError("运行不存在")
    if run.status in _TERMINAL_STATUSES:
        return {"ok": True, "run_id": run.id, "status": run.status}
    cancel_run(run.id)
    return {"ok": True, "run_id": run.id}


@router.get("/runs")
async def list_runs(db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(AgentRun).order_by(AgentRun.id.desc()).limit(50))
    return {"runs": [_run_to_dict(r) for r in result.scalars()]}


@router.get("/runs/{run_id}")
async def get_run(run_id: int, db: AsyncSession = Depends(get_db)):
    run = await db.get(AgentRun, run_id)
    if run is None:
        raise NotFoundError("运行不存在")
    events = (
        await db.execute(
            select(AgentEvent).where(AgentEvent.run_id == run_id).order_by(AgentEvent.id)
        )
    ).scalars().all()
    metrics = {
        "event_count": len(events),
        "latency_ms": sum(e.latency_ms or 0 for e in events),
        "prompt_tokens": sum(e.prompt_tokens or 0 for e in events),
        "completion_tokens": sum(e.completion_tokens or 0 for e in events),
        "error_count": sum(1 for e in events if e.event_type == "error"),
    }
    return {
        **_run_to_dict(run),
        "metrics": metrics,
        "events": [
            {
                "id": e.id,
                "type": e.event_type,
                "payload": {**e.payload, "event_seq": e.id},
                "created_at": e.created_at.isoformat() if e.created_at else None,
            }
            for e in events
        ],
    }
