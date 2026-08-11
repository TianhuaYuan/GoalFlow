"""Learning event ledger and user-confirmable intervention proposals."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from core.database import get_db
from core.exceptions import AppError, NotFoundError
from models.intervention import InterventionProposal
from models.learning_event import LearningEvidence, LearningEvent
from schemas.learning import EVENT_TYPES, InterventionDecisionRequest, LearningEventCreate
from services.learning.event_bus import create_and_publish
from services.learning.policy import propose_intervention
from services.learning.state import state_from_scores
from services.learning.runtime import decide_intervention_transaction, propose_for_event

router = APIRouter(prefix="/learning")


def _event_view(event: LearningEvent) -> dict:
    return {
        "id": event.id,
        "event_id": event.event_id,
        "event_type": event.event_type,
        "aggregate_type": event.aggregate_type,
        "aggregate_id": event.aggregate_id,
        "subject": event.subject,
        "payload": event.payload,
        "caused_by": event.caused_by,
        "created_at": event.created_at.isoformat() if event.created_at else None,
    }


def _proposal_view(proposal: InterventionProposal) -> dict:
    return {
        "id": proposal.id,
        "event_id": proposal.event_id,
        "kind": proposal.kind,
        "rationale": proposal.rationale,
        "status": proposal.status,
        "requires_user_confirmation": proposal.requires_user_confirmation,
        "task_id": proposal.task_id,
        "decision_reason": proposal.decision_reason,
        "created_at": proposal.created_at.isoformat() if proposal.created_at else None,
    }


@router.post("/events", status_code=status.HTTP_201_CREATED)
async def create_event(body: LearningEventCreate, request: Request, db: AsyncSession = Depends(get_db)):
    if body.event_type not in EVENT_TYPES:
        raise AppError("unsupported learning event type", status_code=400, error_code="unsupported_event_type")
    actor = getattr(request.state, "actor", None)
    workspace_id = actor.workspace_id if actor else 1
    event = await create_and_publish(
        db,
        event_type=body.event_type,
        source="learning_api",
        subject=body.subject or str(body.payload.get("topic", "")),
        aggregate_type=body.aggregate_type,
        aggregate_id=body.aggregate_id,
        payload=body.payload,
        caused_by=body.caused_by,
        workspace_id=workspace_id,
        idempotency_key=request.headers.get("Idempotency-Key"),
    )
    proposal = await propose_for_event(db, event, workspace_id=workspace_id)
    await db.commit()
    await db.refresh(event)
    if proposal:
        await db.refresh(proposal)
    return {"event": _event_view(event), "proposal": _proposal_view(proposal) if proposal else None}


@router.get("/events")
async def list_learning_events(request: Request, limit: int = 50, db: AsyncSession = Depends(get_db)):
    workspace_id = getattr(getattr(request, "state", None), "actor", None)
    workspace_id = workspace_id.workspace_id if workspace_id else 1
    rows = (await db.execute(select(LearningEvent).where(LearningEvent.workspace_id == workspace_id).order_by(LearningEvent.id.desc()).limit(max(1, min(limit, 100))))).scalars().all()
    return {"events": [_event_view(row) for row in rows]}


@router.get("/events/{event_id}/evidence")
async def event_evidence(event_id: int, db: AsyncSession = Depends(get_db)):
    event = await db.get(LearningEvent, event_id)
    if event is None:
        raise NotFoundError("learning event not found")
    rows = (await db.execute(select(LearningEvidence).where(LearningEvidence.event_id == event.event_id).order_by(LearningEvidence.id))).scalars().all()
    return {"event": _event_view(event), "items": [{
        "id": row.id,
        "event_id": row.event_id,
        "kind": row.kind,
        "subject": row.subject,
        "value": row.value,
        "summary": row.summary,
        "provenance": row.provenance,
    } for row in rows]}


@router.get("/interventions")
async def list_interventions(request: Request, db: AsyncSession = Depends(get_db)):
    actor = getattr(request.state, "actor", None)
    workspace_id = actor.workspace_id if actor else 1
    rows = (await db.execute(select(InterventionProposal).where(InterventionProposal.workspace_id == workspace_id).order_by(InterventionProposal.id.desc()).limit(50))).scalars().all()
    return {"interventions": [_proposal_view(row) for row in rows]}


@router.post("/interventions/{proposal_id}/approve")
async def decide_intervention(proposal_id: int, body: InterventionDecisionRequest, request: Request, db: AsyncSession = Depends(get_db)):
    actor = getattr(request.state, "actor", None)
    workspace_id = actor.workspace_id if actor else 1
    proposal, task, event = await decide_intervention_transaction(
        db,
        proposal_id=proposal_id,
        approved=body.approved,
        action=body.action,
        reason=body.reason,
        workspace_id=workspace_id,
    )
    return {"intervention": _proposal_view(proposal), "task": task.to_dict() if task else None, "event_id": event.event_id}
