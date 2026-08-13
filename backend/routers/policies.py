"""教学策略（/api/policies）：查看当前 active 策略（策略演化由 Agent weekly_report intent 内部触发）。"""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from core.database import get_db
from models.policy import CoachPolicy

router = APIRouter(prefix="/policies")


def _policy_to_dict(p: CoachPolicy) -> dict:
    return {
        "id": p.id,
        "name": p.name,
        "content": p.content,
        "version": p.version,
        "status": p.status,
        "rationale": p.rationale,
        "created_at": p.created_at.isoformat() if p.created_at else None,
    }


@router.get("")
async def list_policies(db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(CoachPolicy).order_by(CoachPolicy.version.desc()))
    return {"policies": [_policy_to_dict(p) for p in result.scalars()]}


@router.get("/active")
async def get_active(db: AsyncSession = Depends(get_db)):
    result = await db.execute(
        select(CoachPolicy).where(CoachPolicy.status == "active").order_by(CoachPolicy.version.desc())
    )
    p = result.scalars().first()
    return {"policy": _policy_to_dict(p) if p else None}
