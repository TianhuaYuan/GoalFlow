"""Application service for evidence and intervention state transitions."""

from __future__ import annotations

from datetime import datetime
from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from core.exceptions import AppError, NotFoundError
from models.intervention import InterventionProposal
from models.learning_event import LearningEvidence, LearningEvent
from models.outbox import OutboxMessage
from models.target import LearningTask
from services.learning.event_bus import create_and_publish
from services.learning.outbox import enqueue_outbox
from services.learning.policy import propose_intervention
from services.learning.state import state_from_scores


async def propose_for_event(
    db: AsyncSession,
    event: LearningEvent,
    *,
    workspace_id: int = 1,
) -> InterventionProposal | None:
    if event.event_type not in {"quiz.completed", "review.rated", "feynman.evaluated", "assessment.answer_submitted", "interview.turn_submitted"}:
        return None
    if not event.subject:
        return None
    scores = (
        await db.execute(
            select(LearningEvidence.value)
            .where(
                LearningEvidence.workspace_id == workspace_id,
                LearningEvidence.subject == event.subject,
                LearningEvidence.value.is_not(None),
            )
            .order_by(LearningEvidence.id)
        )
    ).scalars().all()
    state = state_from_scores(event.subject, [float(score) for score in scores], due_reviews=0)
    decision = propose_intervention(state)
    key = f"proposal:{event.event_id}:{decision.kind}"
    existing = await db.scalar(select(InterventionProposal).where(InterventionProposal.decision_key == key).limit(1))
    if existing is not None:
        return existing
    proposal = InterventionProposal(
        workspace_id=workspace_id,
        event_id=event.event_id,
        kind=decision.kind,
        rationale=decision.rationale,
        status="draft",
        requires_user_confirmation=decision.requires_user_confirmation,
        decision_key=key,
    )
    db.add(proposal)
    await db.flush()
    return proposal


async def decide_intervention_transaction(
    db: AsyncSession,
    *,
    proposal_id: int,
    approved: bool,
    action: str | None = None,
    reason: str = "",
    workspace_id: int = 1,
) -> tuple[InterventionProposal, LearningTask | None, LearningEvent]:
    proposal = await db.scalar(
        select(InterventionProposal).where(
            InterventionProposal.id == proposal_id,
            InterventionProposal.workspace_id == workspace_id,
        )
    )
    if proposal is None:
        raise NotFoundError("intervention proposal not found")
    decision = action or ("approved" if approved else "rejected")
    if decision not in {"approved", "rejected", "deferred", "undone"}:
        raise AppError("invalid intervention action", status_code=400, error_code="invalid_intervention_action")
    if proposal.status not in {"draft", "deferred"} and decision != "undone":
        raise AppError("intervention proposal already decided", status_code=409, error_code="proposal_already_decided")

    now = datetime.utcnow()
    proposal.status = decision
    proposal.decision_reason = reason or None
    proposal.decided_at = now
    task: LearningTask | None = None
    event_type = {
        "approved": "intervention.confirmed",
        "rejected": "intervention.rejected",
        "deferred": "intervention.deferred",
        "undone": "intervention.deferred",
    }[decision]
    if decision == "approved":
        task_key = f"task:proposal:{proposal.id}"
        task = await db.scalar(select(LearningTask).where(LearningTask.idempotency_key == task_key).limit(1))
        if task is None:
            task = LearningTask(
                workspace_id=workspace_id,
                title=f"{proposal.kind}: {proposal.rationale}",
                description="由证据驱动策略生成，完成后请提交结果以更新能力状态。",
                task_type="review" if proposal.kind == "review" else "learn",
                status="todo",
                importance=1,
                source_proposal_id=proposal.id,
                idempotency_key=task_key,
            )
            db.add(task)
            await db.flush()
        proposal.task_id = task.id

    event = await create_and_publish(
        db,
        event_type=event_type,
        source="learning_runtime",
        subject=proposal.kind,
        aggregate_type="intervention",
        aggregate_id=str(proposal.id),
        payload={"proposal_id": proposal.id, "task_id": task.id if task else None, "action": decision, "reason": reason},
        workspace_id=workspace_id,
        idempotency_key=f"intervention:{proposal.id}:{decision}",
    )
    await enqueue_outbox(
        db,
        workspace_id=workspace_id,
        aggregate_type="intervention",
        aggregate_id=str(proposal.id),
        event_type=event_type,
        payload={"proposal_id": proposal.id, "task_id": task.id if task else None, "event_id": event.event_id},
        message_id=f"outbox:intervention:{proposal.id}:{decision}",
    )
    await db.commit()
    await db.refresh(proposal)
    if task:
        await db.refresh(task)
    return proposal, task, event
