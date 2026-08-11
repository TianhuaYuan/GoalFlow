"""Small in-process event bus for the private single-user runtime."""

from __future__ import annotations

import json
import logging
from collections import defaultdict
from collections.abc import Awaitable, Callable

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from models.learning_event import LearningEvidence, LearningEvent

Subscriber = Callable[[AsyncSession, LearningEvent], Awaitable[None]]
logger = logging.getLogger(__name__)

ALLOWED_EVENT_TYPES = {
    "assessment.started",
    "chat.message",
    "assessment.answer_submitted",
    "quiz.completed",
    "interview.started",
    "interview.turn_submitted",
    "interview.completed",
    "review.rated",
    "feynman.evaluated",
    "material.imported",
    "task.completed",
    "task.started",
    "task.skipped",
    "task.postponed",
    "task.undone",
    "task.action",
    "focus.recorded",
    "intervention.confirmed",
    "intervention.rejected",
    "intervention.deferred",
    "capability.completed",
}


class EventBus:
    def __init__(self) -> None:
        self._subscribers: dict[str, list[Subscriber]] = defaultdict(list)

    def subscribe(self, event_type: str, subscriber: Subscriber) -> None:
        self._subscribers[event_type].append(subscriber)

    async def publish(self, db: AsyncSession, event: LearningEvent) -> None:
        for subscriber in (*self._subscribers.get(event.event_type, []), _default_evidence):
            try:
                await subscriber(db, event)
            except Exception:  # noqa: BLE001
                logger.exception("learning event subscriber failed: %s", event.event_type)
        if event.subject:
            try:
                from services.learning.projector import project_subject

                await project_subject(db, workspace_id=event.workspace_id, subject=event.subject, event=event)
            except Exception:  # noqa: BLE001
                logger.exception("learning state projection failed: %s", event.event_type)


async def _default_evidence(db: AsyncSession, event: LearningEvent) -> None:
    existing = await db.scalar(select(LearningEvidence.id).where(LearningEvidence.event_id == event.event_id).limit(1))
    if existing is not None:
        return
    payload = event.payload or {}
    score = payload.get("score")
    evidence = LearningEvidence(
        event_id=event.event_id,
        subject=event.subject or str(payload.get("topic", "")),
        evidence_type="assessment_result" if event.event_type == "quiz.completed" else "observation",
        kind="assessment_result" if event.event_type == "quiz.completed" else "behavioral_signal",
        value=float(score) if isinstance(score, (int, float)) else None,
        summary=f"{event.event_type} recorded from {event.source}.",
        provenance={"aggregate_type": event.aggregate_type, "aggregate_id": event.aggregate_id, "payload": payload},
    )
    db.add(evidence)


event_bus = EventBus()


async def create_and_publish(
    db: AsyncSession,
    *,
    event_type: str,
    source: str,
    subject: str = "",
    aggregate_type: str = "learning",
    aggregate_id: str = "",
    payload: dict | None = None,
    caused_by: str = "user",
    workspace_id: int = 1,
    idempotency_key: str | None = None,
    correlation_id: str | None = None,
    causation_id: str | None = None,
) -> LearningEvent:
    if event_type not in ALLOWED_EVENT_TYPES:
        raise ValueError(f"Unsupported learning event type: {event_type}")
    if idempotency_key:
        existing = await db.scalar(select(LearningEvent).where(LearningEvent.idempotency_key == idempotency_key).limit(1))
        if existing is not None:
            return existing
    event = LearningEvent(
        workspace_id=workspace_id,
        event_type=event_type,
        source=source,
        subject=subject,
        aggregate_type=aggregate_type,
        aggregate_id=aggregate_id,
        caused_by=caused_by,
        idempotency_key=idempotency_key,
        correlation_id=correlation_id,
        causation_id=causation_id,
        payload=payload or {},
        payload_json=json.dumps(payload or {}, ensure_ascii=False),
    )
    db.add(event)
    await db.flush()
    await event_bus.publish(db, event)
    return event
