"""教学策略（/api/policies）：版本化 + 回滚 + 演化触发。"""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from core.database import get_db
from core.exceptions import NotFoundError
from models.policy import CoachPolicy
from models.provider import LLMProvider
from services.llm.client import LLMClient
from services.meta_coach import evolve_policy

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


@router.post("/evolve")
async def evolve(db: AsyncSession = Depends(get_db)):
    """Reflexion 演化：产生新版本策略（LLM 或规则）。"""
    llm_client: LLMClient | None = None
    provider_result = await db.execute(select(LLMProvider).where(LLMProvider.is_active == True))  # noqa: E712
    provider = provider_result.scalars().first()
    if provider is not None:
        llm_client = LLMClient(base_url=provider.base_url, api_key=provider.api_key, model=provider.model)

    policy = await evolve_policy(db, llm_client)
    return {"policy": _policy_to_dict(policy)}


@router.post("/{policy_id}/rollback")
async def rollback(policy_id: int, db: AsyncSession = Depends(get_db)):
    """回滚到指定版本（该版本激活，其余归档）。"""
    target = await db.get(CoachPolicy, policy_id)
    if target is None:
        raise NotFoundError("策略不存在")
    others = (await db.execute(select(CoachPolicy).where(CoachPolicy.id != policy_id))).scalars()
    for p in others:
        p.status = "archived"
    target.status = "active"
    await db.commit()
    await db.refresh(target)
    return {"policy": _policy_to_dict(target)}
