"""费曼讲回去（/api/feynman）：文字评估 → 掌握度更新 → 盲区标注。"""

from __future__ import annotations

import logging

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from core.database import get_db
from models.blindspot import BlindspotProfile
from models.provider import LLMProvider
from schemas.feynman import FeynmanEvaluate
from services.adaptive import apply_adaptive
from services.feynman_evaluator import evaluate_feynman
from services.llm.client import LLMClient
from services.llm.usage import record_usage

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/feynman")


@router.post("/evaluate")
async def evaluate(body: FeynmanEvaluate, db: AsyncSession = Depends(get_db)):
    """评估讲回去：得分 + 缺口标签 + 掌握度联动。"""
    llm_client: LLMClient | None = None
    result = await db.execute(select(LLMProvider).where(LLMProvider.is_active == True))  # noqa: E712
    provider = result.scalars().first()
    if provider is not None:
        llm_client = LLMClient(base_url=provider.base_url, api_key=provider.api_key, model=provider.model)

    feynman = await evaluate_feynman(body.topic, body.explanation, llm_client)

    # 掌握度联动（source=feynman）
    adaptive = await apply_adaptive(
        db,
        topic=body.topic,
        score=feynman.score,
        source="feynman",
    )

    # 盲区标注：评估中暴露的缺口，关联/新建 blindspot
    flagged: list[str] = []
    for gap_key in feynman.gap_types:
        existing = (
            await db.execute(select(BlindspotProfile).where(BlindspotProfile.pattern_type == gap_key))
        ).scalars().first()
        if existing is None:
            from services.mri import GAP_CATEGORIES

            cat = next((g for g in GAP_CATEGORIES if g["key"] == gap_key), None)
            if cat is not None:
                db.add(
                    BlindspotProfile(
                        title=f"你总是{cat['label']}",
                        pattern_type=gap_key,
                        description=cat["desc"],
                        evidence=[{"source": "feynman", "topic": body.topic, "reason": feynman.feedback}],
                        severity=1,
                        status="open",
                    )
                )
        flagged.append(gap_key)

    if llm_client is not None:
        try:
            await record_usage(db, feature="费曼评估", provider="llm", model=llm_client.model)
        except Exception:  # noqa: BLE001
            pass

    await db.commit()

    return {
        "score": feynman.score,
        "feedback": feynman.feedback,
        "score_points": feynman.score_points,
        "evidence_failures": feynman.evidence_failures,
        "gap_types": flagged,
        "evaluated_by": feynman.evaluated_by,
        "adaptive": adaptive,
    }
