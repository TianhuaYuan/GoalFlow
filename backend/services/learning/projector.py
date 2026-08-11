from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from models.learning_event import LearningEvidence, LearningEvent
from models.learning_state import LearningStateSnapshot
from services.learning.state import state_from_scores


async def project_subject(
    db: AsyncSession,
    *,
    workspace_id: int,
    subject: str,
    event: LearningEvent | None = None,
) -> LearningStateSnapshot:
    evidence = (
        await db.execute(
            select(LearningEvidence)
            .where(LearningEvidence.workspace_id == workspace_id, LearningEvidence.subject == subject)
            .order_by(LearningEvidence.id)
        )
    ).scalars().all()
    scores = [float(row.value) for row in evidence if row.value is not None]
    snapshot = await db.scalar(
        select(LearningStateSnapshot).where(
            LearningStateSnapshot.workspace_id == workspace_id,
            LearningStateSnapshot.subject == subject,
        )
    )
    calculated = state_from_scores(subject, scores)
    if snapshot is None:
        snapshot = LearningStateSnapshot(workspace_id=workspace_id, subject=subject)
        db.add(snapshot)
    # SQLAlchemy applies Python defaults during INSERT execution, not when the
    # object is constructed.  Coalesce here so a freshly-created snapshot can
    # be projected before its first flush.
    snapshot.version = (snapshot.version or 0) + 1
    snapshot.mastery = calculated.mastery
    snapshot.uncertainty = max(0.05, 1.0 - calculated.confidence)
    snapshot.error_streak = calculated.error_streak
    snapshot.evidence_count = len(evidence)
    snapshot.projected_from_event_id = event.event_id if event else snapshot.projected_from_event_id
    await db.flush()
    return snapshot
