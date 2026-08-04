"""首次启动引导（/api/onboarding）：配 LLM → 设目标 → 标记完成。

M2 完成前半段（配 LLM + 设目标）；M3 在此基础上生成学习计划。
"""

from __future__ import annotations

import logging

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from core.database import get_db
from core.exceptions import NotFoundError
from models.provider import LLMProvider
from models.target import LearningTarget
from schemas.onboarding import OnboardingComplete
from services.profile import get_or_create_profile

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/onboarding")


async def _count(db: AsyncSession, model) -> int:
    result = await db.execute(select(func.count()).select_from(model))
    return result.scalar_one()


@router.get("/status")
async def onboarding_status(db: AsyncSession = Depends(get_db)):
    profile = await get_or_create_profile(db)
    provider_count = await _count(db, LLMProvider)
    target_count = await _count(db, LearningTarget)
    return {
        "done": profile.onboarding_done,
        "has_provider": provider_count > 0,
        "has_target": target_count > 0,
    }


@router.get("")
async def get_onboarding(db: AsyncSession = Depends(get_db)):
    profile = await get_or_create_profile(db)
    provider_count = await _count(db, LLMProvider)
    target_count = await _count(db, LearningTarget)
    return {
        "profile": profile.to_dict(),
        "has_provider": provider_count > 0,
        "has_target": target_count > 0,
    }


@router.post("/complete")
async def complete_onboarding(body: OnboardingComplete, db: AsyncSession = Depends(get_db)):
    """提交引导：写入画像 → 激活 provider（可选）→ 创建首个目标。"""
    profile = await get_or_create_profile(db)
    profile.goal = body.goal
    if body.nickname:
        profile.nickname = body.nickname
    if body.background:
        profile.background = body.background

    # 激活指定 provider（单选）
    if body.provider_id is not None:
        provider = await db.get(LLMProvider, body.provider_id)
        if provider is None:
            raise NotFoundError("Provider 不存在")
        # 将其他 provider 置为非激活（单选）
        others = (await db.execute(select(LLMProvider).where(LLMProvider.id != provider.id))).scalars()
        for p in others:
            p.is_active = False
        provider.is_active = True

    # 创建首个目标（若还没有目标）
    target_count = await _count(db, LearningTarget)
    if target_count == 0:
        title = body.title or (body.goal[:28] + ("…" if len(body.goal) > 28 else ""))
        target = LearningTarget(title=title, description=body.goal, is_active=True)
        db.add(target)

    profile.onboarding_done = True
    await db.commit()

    status = await onboarding_status(db)
    return {"ok": True, **status}
