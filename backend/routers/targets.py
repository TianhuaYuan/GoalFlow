"""目标管理（/api/targets）：多目标切换/暂停/归档。"""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from core.database import get_db
from core.exceptions import NotFoundError
from models.provider import LLMProvider
from models.target import LearningTarget
from schemas.target import TargetCreate, TargetParse, TargetUpdate
from services.llm.client import LLMClient
from services.target_parser import parse_target_text

router = APIRouter(prefix="/targets")


async def _deactivate_others(db: AsyncSession, keep_id: int) -> None:
    result = await db.execute(select(LearningTarget).where(LearningTarget.id != keep_id))
    for t in result.scalars():
        t.is_active = False


@router.get("")
async def list_targets(db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(LearningTarget).order_by(LearningTarget.created_at))
    return {"targets": [t.to_dict() for t in result.scalars()]}


@router.post("/parse")
async def parse_target(body: TargetParse, db: AsyncSession = Depends(get_db)):
    """自然语言建目标：从一句话提取标题/描述/期限（LLM，失败回退）。"""
    llm_client: LLMClient | None = None
    result = await db.execute(select(LLMProvider).where(LLMProvider.is_active == True))  # noqa: E712
    provider = result.scalars().first()
    if provider is not None:
        llm_client = LLMClient(base_url=provider.base_url, api_key=provider.api_key, model=provider.model)
    parsed = await parse_target_text(body.text, llm_client)
    return {"parsed": parsed, "used_llm": llm_client is not None}


@router.get("/active")
async def get_active(db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(LearningTarget).where(LearningTarget.is_active == True))  # noqa: E712
    target = result.scalars().first()
    return {"target": target.to_dict() if target else None}


@router.post("")
async def create_target(body: TargetCreate, db: AsyncSession = Depends(get_db)):
    if body.is_active:
        await _deactivate_others(db, keep_id=-1)
    target = LearningTarget(
        title=body.title,
        description=body.description,
        deadline=body.deadline,
        is_active=body.is_active,
    )
    db.add(target)
    await db.commit()
    await db.refresh(target)
    return target.to_dict()


@router.put("/{target_id}")
async def update_target(target_id: int, body: TargetUpdate, db: AsyncSession = Depends(get_db)):
    target = await db.get(LearningTarget, target_id)
    if target is None:
        raise NotFoundError("目标不存在")
    if body.is_active:
        await _deactivate_others(db, keep_id=target_id)
    updates = body.model_dump(exclude_unset=True)
    for key, value in updates.items():
        setattr(target, key, value)
    await db.commit()
    await db.refresh(target)
    return target.to_dict()


@router.delete("/{target_id}")
async def delete_target(target_id: int, db: AsyncSession = Depends(get_db)):
    target = await db.get(LearningTarget, target_id)
    if target is None:
        raise NotFoundError("目标不存在")
    await db.delete(target)
    await db.commit()
    return {"ok": True}


@router.post("/{target_id}/activate")
async def activate_target(target_id: int, db: AsyncSession = Depends(get_db)):
    target = await db.get(LearningTarget, target_id)
    if target is None:
        raise NotFoundError("目标不存在")
    await _deactivate_others(db, keep_id=target_id)
    target.is_active = True
    target.status = "active"
    await db.commit()
    await db.refresh(target)
    return target.to_dict()
