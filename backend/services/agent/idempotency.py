"""Claim/complete helpers for side-effecting Agent actions."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from models.agent import AgentActionExecution


class ActionAlreadyRunning(RuntimeError):
    pass


async def claim_action(
    db: AsyncSession,
    *,
    run_id: int,
    action_name: str,
    idempotency_key: str,
) -> tuple[bool, AgentActionExecution]:
    """Return existing execution or atomically create a new running claim."""
    execution = AgentActionExecution(
        run_id=run_id,
        action_name=action_name,
        idempotency_key=idempotency_key,
        status="running",
    )
    db.add(execution)
    try:
        await db.flush()
        return True, execution
    except IntegrityError:
        await db.rollback()
        existing = (
            await db.execute(
                select(AgentActionExecution).where(
                    AgentActionExecution.idempotency_key == idempotency_key
                )
            )
        ).scalar_one()
        if existing.status == "running":
            raise ActionAlreadyRunning(f"action already running: {idempotency_key}")
        return False, existing


async def complete_action(
    db: AsyncSession, execution: AgentActionExecution, result: dict
) -> None:
    execution.status = "succeeded"
    execution.result = result
    await db.commit()
