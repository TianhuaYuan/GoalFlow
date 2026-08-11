"""FSRS 复习队列（/api/revision）。"""

from __future__ import annotations

from datetime import timedelta

from fastapi import APIRouter, Depends, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from core.database import get_db
from core.exceptions import NotFoundError
from models.fsrs import FsrsCard
from schemas.revision import RevisionReview
from services.adaptive import apply_adaptive
from services.fsrs_service import card_to_dict, review_card, utc_now
from services.learning_loop import record_learning_event

router = APIRouter(prefix="/revision")


@router.get("/due")
async def due_cards(limit: int = 20, db: AsyncSession = Depends(get_db)):
    """到期待复习卡片（due_date <= now），按到期时间排序。"""
    now = utc_now()
    result = await db.execute(
        select(FsrsCard).where(FsrsCard.due_date <= now).order_by(FsrsCard.due_date).limit(limit)
    )
    return {"cards": [card_to_dict(c) for c in result.scalars()]}


@router.post("/{card_id}/review")
async def review(card_id: int, body: RevisionReview, db: AsyncSession = Depends(get_db)):
    """复习打分 → FSRS 更新调度 + 掌握度联动。"""
    card = await review_card(db, card_id, body.rating)

    # 联动掌握度：Again(1) 记作答错，Good/Easy(3,4) 记作答对
    if body.rating in (3, 4):
        score = 1.0
    elif body.rating == 2:
        score = 0.6
    else:
        score = 0.0
    adaptive = await apply_adaptive(
        db, topic=card.topic, score=score, source="review"
    )
    await record_learning_event(
        db,
        event_type="review.rated",
        source="revision",
        subject=card.topic,
        payload={"card_id": card.id, "rating": body.rating, "score": score},
    )
    await db.commit()

    return {"card": card_to_dict(card), "adaptive": adaptive}


@router.post("/{card_id}/postpone")
async def postpone(card_id: int, request: Request, db: AsyncSession = Depends(get_db)):
    card = await db.get(FsrsCard, card_id)
    if card is None:
        raise NotFoundError("card not found")
    card.due_date = utc_now() + timedelta(days=1)
    await record_learning_event(db, event_type="review.rated", source="revision", subject=card.topic, payload={"card_id": card.id, "action": "postpone"}, idempotency_key=request.headers.get("Idempotency-Key"))
    await db.commit()
    return {"card": card_to_dict(card), "action": "postpone"}
