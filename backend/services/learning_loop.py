"""Event-driven learning loop.

The loop is deliberately capability-oriented: domain code emits facts, this
service records evidence, and policy consumers decide on interventions.  It
does not introduce a central Supervisor or require every request to enter an
agent graph.
"""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from models.learning_event import LearningEvidence, LearningEvent
from services.learning.event_bus import create_and_publish


async def record_learning_event(
    db: AsyncSession,
    *,
    event_type: str,
    source: str,
    subject: str = "",
    payload: dict | None = None,
    workspace_id: int = 1,
    idempotency_key: str | None = None,
) -> LearningEvent:
    normalized_type = "quiz.completed" if event_type == "quiz.attempted" else event_type
    event = await create_and_publish(
        db,
        event_type=normalized_type,
        source=source,
        subject=subject,
        payload=payload,
        aggregate_type="learning",
        aggregate_id=str((payload or {}).get("attempt_id", "")),
        workspace_id=workspace_id,
        idempotency_key=idempotency_key,
    )
    from services.learning.runtime import propose_for_event

    await propose_for_event(db, event, workspace_id=workspace_id)
    return event


async def record_quiz_evidence(
    db: AsyncSession,
    *,
    event: LearningEvent,
    topic: str,
    score: float,
    attempt_id: int,
    question_id: int,
) -> LearningEvidence:
    existing = await db.scalar(
        select(LearningEvidence).where(
            LearningEvidence.event_id == event.event_id,
            LearningEvidence.kind == "assessment_result",
        ).limit(1)
    )
    if existing is not None:
        return existing
    evidence = LearningEvidence(
        event_id=event.event_id,
        subject=topic,
        evidence_type="quiz_score",
        kind="assessment_result",
        value=score,
        summary=f"Quiz attempt {attempt_id} scored {score:.2f}.",
        provenance={"attempt_id": attempt_id, "question_id": question_id},
    )
    db.add(evidence)
    return evidence


async def record_intervention_evidence(
    db: AsyncSession,
    *,
    event: LearningEvent,
    subject: str,
    intervention: str,
    detail: dict | None = None,
) -> LearningEvidence:
    evidence = LearningEvidence(
        event_id=event.event_id,
        subject=subject,
        evidence_type="intervention",
        summary=intervention,
        provenance=detail or {},
    )
    db.add(evidence)
    return evidence
