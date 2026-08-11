from __future__ import annotations

import asyncio
from datetime import datetime
from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from core.exceptions import AppError, NotFoundError
from models.runtime import CapabilityInvocation, CapabilityJob, CapabilityJobEvent
from services.capability.contracts import CapabilityContext
from services.capability.registry import capability_registry

_EXECUTORS: dict[int, asyncio.Task] = {}


async def _append_event(db: AsyncSession, job: CapabilityJob, event_type: str, payload: dict) -> CapabilityJobEvent:
    latest = await db.scalar(select(CapabilityJobEvent.sequence).where(CapabilityJobEvent.job_id == job.id).order_by(CapabilityJobEvent.sequence.desc()).limit(1))
    event = CapabilityJobEvent(
        workspace_id=job.workspace_id,
        job_id=job.id,
        sequence=int(latest or 0) + 1,
        event_type=event_type,
        payload=payload,
    )
    db.add(event)
    await db.flush()
    return event


async def enqueue_job(db: AsyncSession, *, workspace_id: int, capability: str, request: dict, idempotency_key: str) -> CapabilityJob:
    existing = await db.scalar(select(CapabilityJob).where(CapabilityJob.idempotency_key == idempotency_key).limit(1))
    if existing is not None:
        return existing
    job = CapabilityJob(workspace_id=workspace_id, capability=capability, request=request, idempotency_key=idempotency_key)
    db.add(job)
    await db.flush()
    await _append_event(db, job, "queued", {"capability": capability})
    await db.commit()
    await db.refresh(job)
    return job


async def execute_job(job_id: int, workspace_id: int = 1) -> None:
    from core.database import AsyncSessionLocal
    from core.actor import set_workspace, current_workspace_id

    workspace_token = set_workspace(workspace_id)

    try:
        async with AsyncSessionLocal() as db:
            job = await db.get(CapabilityJob, job_id)
            if job is None or job.status not in {"queued", "recoverable"}:
                return
            try:
                capability = capability_registry.get(job.capability)
            except KeyError as exc:
                job.status = "failed"
                job.error = str(exc)
                await _append_event(db, job, "failed", {"error": str(exc)})
                await db.commit()
                return
            job.status = "running"
            job.attempt += 1
            job.started_at = datetime.utcnow()
            await _append_event(db, job, "started", {"attempt": job.attempt})
            invocation = CapabilityInvocation(
                workspace_id=job.workspace_id,
                job_id=job.id,
                capability=job.capability,
                capability_version=capability.spec.version,
                status="running",
                input_snapshot=job.request,
            )
            db.add(invocation)
            await db.commit()

        async with AsyncSessionLocal() as db:
            job = await db.get(CapabilityJob, job_id)
            if job is None:
                return
            capability = capability_registry.get(job.capability)
            started = datetime.utcnow()
            result = await asyncio.wait_for(
                capability.execute(
                    job.request,
                    CapabilityContext(workspace_id=job.workspace_id, job_id=job.id),
                ),
                timeout=capability.spec.timeout_seconds,
            )
            job.result = result.model_dump(mode="json")
            job.status = "succeeded" if result.status == "succeeded" else result.status
            job.error = result.error_message
            job.finished_at = datetime.utcnow()
            invocation = await db.scalar(select(CapabilityInvocation).where(CapabilityInvocation.job_id == job.id).order_by(CapabilityInvocation.id.desc()).limit(1))
            if invocation:
                invocation.status = result.status
                invocation.output_snapshot = result.output
                invocation.latency_ms = int((datetime.utcnow() - started).total_seconds() * 1000)
                invocation.cost_tokens = result.prompt_tokens + result.completion_tokens
            await _append_event(db, job, job.status, {"result": result.model_dump(mode="json")})
            await db.commit()
    except asyncio.CancelledError:
        async with AsyncSessionLocal() as db:
            job = await db.get(CapabilityJob, job_id)
            if job:
                job.status = "cancelled"
                job.finished_at = datetime.utcnow()
                await _append_event(db, job, "cancelled", {})
                await db.commit()
        raise
    except Exception as exc:  # noqa: BLE001
        async with AsyncSessionLocal() as db:
            job = await db.get(CapabilityJob, job_id)
            if job:
                job.error = str(exc)[:2000]
                job.status = "recoverable" if job.attempt < job.max_attempts else "failed"
                await _append_event(db, job, job.status, {"error": str(exc)})
                await db.commit()
    finally:
        current_workspace_id.reset(workspace_token)


def start_job(job_id: int, workspace_id: int = 1) -> None:
    previous = _EXECUTORS.get(job_id)
    if previous and not previous.done():
        return
    _EXECUTORS[job_id] = asyncio.create_task(execute_job(job_id, workspace_id))


async def recover_stale_jobs(max_age_minutes: int = 15) -> int:
    from core.database import AsyncSessionLocal
    from datetime import timedelta

    cutoff = datetime.utcnow() - timedelta(minutes=max_age_minutes)
    recovered = 0
    async with AsyncSessionLocal() as db:
        rows = (await db.execute(select(CapabilityJob).where(CapabilityJob.status == "running", CapabilityJob.started_at < cutoff))).scalars().all()
        for job in rows:
            job.status = "recoverable"
            job.error = "worker interrupted; safe to retry"
            await _append_event(db, job, "recoverable", {"reason": "stale_running_job"})
            recovered += 1
        if recovered:
            await db.commit()
    return recovered


async def cancel_job(db: AsyncSession, job_id: int, workspace_id: int) -> CapabilityJob:
    job = await db.scalar(select(CapabilityJob).where(CapabilityJob.id == job_id, CapabilityJob.workspace_id == workspace_id))
    if job is None:
        raise NotFoundError("capability job not found")
    if job.status in {"succeeded", "failed", "cancelled"}:
        return job
    task = _EXECUTORS.get(job_id)
    if task and not task.done():
        task.cancel()
    job.status = "cancelled"
    job.finished_at = datetime.utcnow()
    await _append_event(db, job, "cancelled", {})
    await db.commit()
    return job


async def retry_job(db: AsyncSession, job_id: int, workspace_id: int) -> CapabilityJob:
    job = await db.scalar(select(CapabilityJob).where(CapabilityJob.id == job_id, CapabilityJob.workspace_id == workspace_id))
    if job is None:
        raise NotFoundError("capability job not found")
    if job.status not in {"failed", "recoverable", "cancelled"}:
        raise AppError("job is not retryable", status_code=409, error_code="job_not_retryable")
    job.status = "queued"
    job.error = None
    await _append_event(db, job, "queued", {"retry": True})
    await db.commit()
    start_job(job.id, job.workspace_id)
    return job
