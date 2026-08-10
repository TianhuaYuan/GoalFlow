"""费曼讲回去（/api/feynman）：文字评估 → 掌握度更新 → 盲区标注。"""

from __future__ import annotations

import logging

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from core.database import get_db
from models.blindspot import BlindspotProfile
from models.fsrs import FsrsCard
from models.provider import LLMProvider
from schemas.feynman import FeynmanEvaluate
from services.adaptive import apply_adaptive
from services.feynman_evaluator import evaluate_feynman
from services.fsrs_service import utc_now
from services.gated_schedule import gated_next_due, is_near_verbatim
from services.llm.client import LLMClient
from services.llm.usage import record_usage
from services.learning_loop import record_learning_event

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

    # 防回音调度（升级自 Feynman-Loop scheduling.py gated_next_due）：费曼讲回去后，
    # 若该主题已有复习卡，按理解度调度下次复习——近逐字复讲不延长间隔，
    # 过早复讲只按"已过时间 / 原间隔"比例 earned。无卡片则不新建（不污染复习队列）。
    try:
        card = (
            await db.execute(
                select(FsrsCard).where(FsrsCard.topic == body.topic).order_by(FsrsCard.id.desc()).limit(1)
            )
        ).scalars().first()
        if card is not None:
            now = utc_now()
            rehearsed = is_near_verbatim(body.explanation, card.last_explanation)
            card.due_date = gated_next_due(
                feynman.score,
                now=now,
                prior_last_reviewed=card.last_review,
                prior_next_due=card.due_date,
                rehearsed=rehearsed,
            )
            card.last_explanation = body.explanation
            card.understanding_level = feynman.score
            card.last_review = now
    except Exception as e:  # noqa: BLE001
        logger.warning("费曼防回音调度失败: %s", e)

    await db.commit()

    await record_learning_event(
        db,
        event_type="feynman.evaluated",
        source="feynman",
        subject=body.topic,
        payload={"score": feynman.score, "gap_types": flagged},
    )
    await db.commit()

    return {
        "score": feynman.score,
        "feedback": feynman.feedback,
        "score_points": feynman.score_points,
        "evidence_failures": feynman.evidence_failures,
        "gap_types": flagged,
        "probes": feynman.probes,  # 未命中得分点的缺口追问（防游戏化）
        "evaluated_by": feynman.evaluated_by,
        "adaptive": adaptive,
    }
