"""Learning intervention proposals: list + user-confirmable approve/reject."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from core.database import get_db
from models.intervention import InterventionProposal
from schemas.learning import InterventionDecisionRequest
from services.learning.runtime import decide_intervention_transaction

router = APIRouter(prefix="/learning")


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


@router.get("/interventions")
async def list_interventions(db: AsyncSession = Depends(get_db)):
    rows = (await db.execute(select(InterventionProposal).order_by(InterventionProposal.id.desc()).limit(50))).scalars().all()
    return {"interventions": [_proposal_view(row) for row in rows]}


@router.post("/interventions/{proposal_id}/approve")
async def decide_intervention(proposal_id: int, body: InterventionDecisionRequest, db: AsyncSession = Depends(get_db)):
    proposal, task, event = await decide_intervention_transaction(
        db,
        proposal_id=proposal_id,
        approved=body.approved,
        action=body.action,
        reason=body.reason,
        workspace_id=1,
    )
    return {"intervention": _proposal_view(proposal), "task": task.to_dict() if task else None, "event_id": event.event_id}
