from __future__ import annotations

import asyncio
import json

from fastapi import APIRouter, Depends, Header, Request
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from core.database import AsyncSessionLocal, get_db
from models.runtime import CapabilityJob, CapabilityJobEvent
from services.capability.registry import capability_registry
from services.capability.runtime import cancel_job, enqueue_job, retry_job, start_job

router = APIRouter(prefix="/jobs")


def _workspace(request: Request) -> int:
    actor = getattr(request.state, "actor", None)
    return actor.workspace_id if actor else 1


@router.get("/capabilities")
async def list_capabilities():
    return {"capabilities": [spec.model_dump(mode="json") for spec in capability_registry.list()]}


@router.post("")
async def create_job(request: Request, db: AsyncSession = Depends(get_db), idempotency_key: str | None = Header(default=None, alias="Idempotency-Key")):
    body = await request.json()
    key = idempotency_key or f"job:{body.get('capability')}:{json.dumps(body.get('request', {}), sort_keys=True)}"
    job = await enqueue_job(db, workspace_id=_workspace(request), capability=str(body.get("capability", "")), request=dict(body.get("request") or {}), idempotency_key=key)
    start_job(job.id, job.workspace_id)
    return {"job": {"id": job.id, "capability": job.capability, "status": job.status, "idempotency_key": job.idempotency_key}}


@router.get("")
async def list_jobs(request: Request, db: AsyncSession = Depends(get_db), limit: int = 30):
    rows = (await db.execute(select(CapabilityJob).where(CapabilityJob.workspace_id == _workspace(request)).order_by(CapabilityJob.id.desc()).limit(max(1, min(limit, 100))))).scalars().all()
    return {"jobs": [{"id": row.id, "capability": row.capability, "status": row.status, "error": row.error, "result": row.result} for row in rows]}


@router.post("/{job_id}/cancel")
async def cancel(job_id: int, request: Request, db: AsyncSession = Depends(get_db)):
    job = await cancel_job(db, job_id, _workspace(request))
    return {"job": {"id": job.id, "status": job.status}}


@router.post("/{job_id}/retry")
async def retry(job_id: int, request: Request, db: AsyncSession = Depends(get_db)):
    job = await retry_job(db, job_id, _workspace(request))
    return {"job": {"id": job.id, "status": job.status}}


@router.get("/{job_id}/events")
async def stream_events(job_id: int, request: Request, db: AsyncSession = Depends(get_db), last_event_id: int = Header(default=0, alias="Last-Event-ID")):
    workspace_id = _workspace(request)
    job = await db.scalar(select(CapabilityJob).where(CapabilityJob.id == job_id, CapabilityJob.workspace_id == workspace_id))
    if job is None:
        from core.exceptions import NotFoundError
        raise NotFoundError("capability job not found")

    async def generate():
        cursor = last_event_id
        for _ in range(120):
            async with AsyncSessionLocal() as stream_db:
                rows = (await stream_db.execute(select(CapabilityJobEvent).where(CapabilityJobEvent.job_id == job_id, CapabilityJobEvent.workspace_id == workspace_id, CapabilityJobEvent.id > cursor).order_by(CapabilityJobEvent.id))).scalars().all()
                for event in rows:
                    cursor = event.id
                    yield f"id: {event.id}\nevent: {event.event_type}\ndata: {json.dumps(event.payload, ensure_ascii=False)}\n\n"
            await asyncio.sleep(0.5)

    return StreamingResponse(generate(), media_type="text/event-stream", headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})
