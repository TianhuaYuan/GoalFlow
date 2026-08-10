"""Read-only observability API for the event-driven learning loop."""

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from core.database import get_db
from models.learning_event import LearningEvidence, LearningEvent

router = APIRouter(prefix="/learning-loop")


@router.get("/events")
async def list_events(limit: int = 30, db: AsyncSession = Depends(get_db)):
    safe_limit = max(1, min(limit, 100))
    events = (
        await db.execute(select(LearningEvent).order_by(LearningEvent.id.desc()).limit(safe_limit))
    ).scalars().all()
    return {
        "events": [
            {
                "id": event.id,
                "event_id": event.event_id,
                "type": event.event_type,
                "source": event.source,
                "subject": event.subject,
                "state": event.state,
                "payload": event.payload,
                "created_at": event.created_at.isoformat() if event.created_at else None,
            }
            for event in events
        ]
    }


@router.get("/evidence")
async def list_evidence(subject: str | None = None, limit: int = 50, db: AsyncSession = Depends(get_db)):
    stmt = select(LearningEvidence)
    if subject:
        stmt = stmt.where(LearningEvidence.subject == subject)
    rows = (await db.execute(stmt.order_by(LearningEvidence.id.desc()).limit(max(1, min(limit, 100))))).scalars().all()
    return {
        "evidence": [
            {
                "id": row.id,
                "event_id": row.event_id,
                "subject": row.subject,
                "type": row.evidence_type,
                "value": row.value,
                "summary": row.summary,
                "provenance": row.provenance,
                "created_at": row.created_at.isoformat() if row.created_at else None,
            }
            for row in rows
        ]
    }
