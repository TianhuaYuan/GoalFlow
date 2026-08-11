from __future__ import annotations

from datetime import datetime, timedelta
from uuid import uuid4

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from models.outbox import OutboxMessage


async def enqueue_outbox(
    db: AsyncSession,
    *,
    workspace_id: int,
    aggregate_type: str,
    aggregate_id: str,
    event_type: str,
    payload: dict,
    message_id: str | None = None,
) -> OutboxMessage:
    message = OutboxMessage(
        workspace_id=workspace_id,
        message_id=message_id or f"outbox-{uuid4().hex}",
        aggregate_type=aggregate_type,
        aggregate_id=aggregate_id,
        event_type=event_type,
        payload=payload,
    )
    db.add(message)
    await db.flush()
    return message


async def claim_pending(db: AsyncSession, *, limit: int = 20, lease_seconds: int = 60) -> list[OutboxMessage]:
    now = datetime.utcnow()
    rows = (
        await db.execute(
            select(OutboxMessage)
            .where(
                OutboxMessage.status == "pending",
                OutboxMessage.available_at <= now,
            )
            .order_by(OutboxMessage.id)
            .limit(max(1, min(limit, 100)))
        )
    ).scalars().all()
    for row in rows:
        row.status = "claimed"
        row.claimed_at = now
        row.attempt += 1
    await db.commit()
    return rows


async def mark_processed(db: AsyncSession, message_id: str) -> None:
    await db.execute(
        update(OutboxMessage)
        .where(OutboxMessage.message_id == message_id)
        .values(status="processed", processed_at=datetime.utcnow())
    )
    await db.commit()


async def mark_retry(db: AsyncSession, message_id: str, error: str, *, delay_seconds: int = 30) -> None:
    await db.execute(
        update(OutboxMessage)
        .where(OutboxMessage.message_id == message_id)
        .values(
            status="pending",
            available_at=datetime.utcnow() + timedelta(seconds=delay_seconds),
            last_error=error[:2000],
        )
    )
    await db.commit()
