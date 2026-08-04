"""FSRS 遗忘曲线复习调度（py-fsrs 直接集成）。

数据库 FsrsCard 存 naive UTC 时间；FSRS 内部用 aware UTC。
New=0 / Learning=1 / Review=2 / Relearning=3（与 fsrs.State 对齐）。
"""

from __future__ import annotations

from datetime import datetime, timezone

from fsrs import Card as FSRS_Card
from fsrs import Rating, Scheduler, State
from sqlalchemy.ext.asyncio import AsyncSession

from core.exceptions import NotFoundError
from models.fsrs import FsrsCard

_scheduler = Scheduler()

_UTCTZ = timezone.utc


def utc_now() -> datetime:
    """当前 UTC 时间（naive，用于 DB 存储比较）。"""
    return datetime.now(_UTCTZ).replace(tzinfo=None)


def _to_fsrs(card: FsrsCard) -> FSRS_Card:
    # fsrs 6.x 无 New(0)：DB state=0 表示从未复习，用默认构造（state=Learning, 初始参数）
    if card.state is None or card.state == 0:
        return FSRS_Card()
    due = (card.due_date or utc_now())
    if due.tzinfo is None:
        due = due.replace(tzinfo=_UTCTZ)
    return FSRS_Card(
        due=due,
        stability=card.stability,
        difficulty=card.difficulty,
        state=State(card.state),
        last_review=card.last_review,
    )


def _apply_fsrs(db_card: FsrsCard, fsrs_card: FSRS_Card) -> None:
    db_card.stability = float(fsrs_card.stability)
    db_card.difficulty = float(fsrs_card.difficulty)
    if fsrs_card.due.tzinfo is not None:
        db_card.due_date = fsrs_card.due.astimezone(_UTCTZ).replace(tzinfo=None)
    else:
        db_card.due_date = fsrs_card.due
    db_card.state = int(fsrs_card.state.value) if fsrs_card.state is not None else 0
    if fsrs_card.last_review is not None:
        lr = fsrs_card.last_review
        db_card.last_review = lr.astimezone(_UTCTZ).replace(tzinfo=None) if lr.tzinfo else lr


async def create_card(
    db: AsyncSession,
    *,
    topic: str,
    question: str,
    answer: str = "",
) -> FsrsCard:
    """创建一张新卡片（答错入队/手动添加）。due=now，立即进入学习队列。"""
    card = FsrsCard(
        topic=topic,
        question=question,
        answer=answer,
        due_date=utc_now(),
        state=0,  # New
    )
    db.add(card)
    await db.commit()
    await db.refresh(card)
    return card


async def review_card(db: AsyncSession, card_id: int, rating: int) -> FsrsCard:
    """按用户评分（1=Again 2=Hard 3=Good 4=Easy）更新 FSRS 调度。"""
    if rating not in (1, 2, 3, 4):
        raise NotFoundError("无效评分（1-4）")
    card = await db.get(FsrsCard, card_id)
    if card is None:
        raise NotFoundError("卡片不存在")
    fsrs_card = _to_fsrs(card)
    new_card, _log = _scheduler.review_card(fsrs_card, Rating(rating))
    _apply_fsrs(card, new_card)
    await db.commit()
    await db.refresh(card)
    return card


def card_to_dict(card: FsrsCard) -> dict:
    return {
        "id": card.id,
        "topic": card.topic,
        "question": card.question,
        "answer": card.answer,
        "stability": round(card.stability, 3),
        "difficulty": round(card.difficulty, 3),
        "due_date": card.due_date.isoformat() if card.due_date else None,
        "state": card.state,
        "last_review": card.last_review.isoformat() if card.last_review else None,
    }
