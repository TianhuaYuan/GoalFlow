"""认知模式 MRI（/api/blindspots）：跨概念盲区画像报告。"""

from __future__ import annotations

import logging

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from core.database import get_db
from core.exceptions import NotFoundError
from models.blindspot import BlindspotProfile
from models.provider import LLMProvider
from models.transfer import TransferAttempt
from schemas.transfer import TransferAnswer
from services.llm.client import LLMClient
from services.mri import profile_to_dict, run_mri
from services.transfer import (
    TRANSFER_GATE,
    blindspot_understanding,
    generate_probe,
    grade_probe,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/blindspots")


@router.get("")
async def list_blindspots(db: AsyncSession = Depends(get_db)):
    """当前盲区画像列表（按严重度排序）。"""
    result = await db.execute(
        select(BlindspotProfile).order_by(BlindspotProfile.severity.desc(), BlindspotProfile.updated_at.desc())
    )
    return {"profiles": [profile_to_dict(p) for p in result.scalars()]}


@router.post("/analyze")
async def analyze(db: AsyncSession = Depends(get_db)):
    """运行 MRI：跨概念聚类系统性错误，生成/更新盲区画像。"""
    llm_client: LLMClient | None = None
    provider_result = await db.execute(select(LLMProvider).where(LLMProvider.is_active == True))  # noqa: E712
    provider = provider_result.scalars().first()
    if provider is not None:
        llm_client = LLMClient(base_url=provider.base_url, api_key=provider.api_key, model=provider.model)

    profiles = await run_mri(db, llm_client)
    return {"profiles": profiles, "used_llm": llm_client is not None, "count": len(profiles)}


@router.post("/{blindspot_id}/probe")
async def transfer_probe(blindspot_id: int, db: AsyncSession = Depends(get_db)):
    """迁移探针（飞轮第④步）：为盲区生成一道新场景应用题。

    门控（升级自 Feynman-Loop loop.py TRANSFER_GATE）：费曼理解度 <0.6 时
    返回提示不测迁移（gated=true，question 为复习提示）。
    """
    blindspot = await db.get(BlindspotProfile, blindspot_id)
    if blindspot is None:
        raise NotFoundError("盲区不存在")
    llm_client: LLMClient | None = None
    provider_result = await db.execute(select(LLMProvider).where(LLMProvider.is_active == True))  # noqa: E712
    provider = provider_result.scalars().first()
    if provider is not None:
        llm_client = LLMClient(base_url=provider.base_url, api_key=provider.api_key, model=provider.model)
    understanding = await blindspot_understanding(db, blindspot)
    gated = understanding is not None and understanding < TRANSFER_GATE
    question = await generate_probe(db, blindspot, llm_client, understanding=understanding)
    return {
        "blindspot_id": blindspot.id,
        "blindspot_title": blindspot.title,
        "question": question,
        "gated": gated,
    }


@router.post("/{blindspot_id}/answer")
async def transfer_answer(blindspot_id: int, body: TransferAnswer, db: AsyncSession = Depends(get_db)):
    """迁移作答判卷：证据化评分 → 记录 → 返回得分。"""
    blindspot = await db.get(BlindspotProfile, blindspot_id)
    if blindspot is None:
        raise NotFoundError("盲区不存在")
    llm_client: LLMClient | None = None
    provider_result = await db.execute(select(LLMProvider).where(LLMProvider.is_active == True))  # noqa: E712
    provider = provider_result.scalars().first()
    if provider is not None:
        llm_client = LLMClient(base_url=provider.base_url, api_key=provider.api_key, model=provider.model)

    attempt = await grade_probe(db, blindspot, body.question, body.user_answer, llm_client)
    return {
        "attempt_id": attempt.id,
        "score": attempt.score,
        "evaluated_by": attempt.evaluated_by,
        "feedback": getattr(attempt, "feedback", ""),
        "evidence_failures": getattr(attempt, "evidence_failures", 0),
    }


@router.get("/{blindspot_id}/progress")
async def transfer_progress(blindspot_id: int, db: AsyncSession = Depends(get_db)):
    """迁移改善曲线：该盲区历次迁移得分（量化改善 40%→78%）。"""
    result = await db.execute(
        select(TransferAttempt)
        .where(TransferAttempt.blindspot_id == blindspot_id)
        .order_by(TransferAttempt.id)
    )
    attempts = result.scalars().all()
    points = [
        {
            "attempt": i + 1,
            "score": round(a.score * 100),
            "evaluated_by": a.evaluated_by,
            "created_at": a.created_at.isoformat() if a.created_at else None,
        }
        for i, a in enumerate(attempts)
    ]
    return {"points": points, "count": len(points)}
