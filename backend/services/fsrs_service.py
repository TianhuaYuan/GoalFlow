"""FSRS 遗忘曲线复习调度（py-fsrs 直接集成）。

数据库 FsrsCard 存 naive UTC 时间；FSRS 内部用 aware UTC。
New=0 / Learning=1 / Review=2 / Relearning=3（与 fsrs.State 对齐）。
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime, timezone

from fsrs import Card as FSRS_Card
from fsrs import Rating, ReviewLog, Scheduler, State
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from core.exceptions import NotFoundError
from models.fsrs import FsrsCard

_scheduler = Scheduler()

_UTCTZ = timezone.utc


def utc_now() -> datetime:
    """当前 UTC 时间（naive，用于 DB 存储比较）。"""
    return datetime.now(_UTCTZ).replace(tzinfo=None)


def _to_fsrs(card: FsrsCard) -> FSRS_Card:
    # fsrs 6.x 无 New(0)：DB state=0 表示从未复习，用默认构造（state=Learning, 初始参数）。
    # card_id 显式带 DB id：Scheduler.reschedule_card 校验 ReviewLog.card_id 与之匹配。
    if card.state is None or card.state == 0:
        return FSRS_Card(card_id=card.id)
    due = (card.due_date or utc_now())
    if due.tzinfo is None:
        due = due.replace(tzinfo=_UTCTZ)
    # DB 存 naive UTC；FSRS 内部需 aware UTC（避免 naive-aware 相减崩溃）
    last_review = card.last_review
    if last_review is not None and last_review.tzinfo is None:
        last_review = last_review.replace(tzinfo=_UTCTZ)
    return FSRS_Card(
        card_id=card.id,
        due=due,
        stability=card.stability,
        difficulty=card.difficulty,
        state=State(card.state),
        last_review=last_review,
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


def get_retrievability(card: FsrsCard) -> float:
    """当前可提取率 R(now)（Scheduler.get_card_retrievability，内部 aware UTC 一致）。

    新卡/无 last_review/无 stability → 0.0；已复习卡 ∈ (0, 1]。
    """
    fsrs_card = _to_fsrs(card)
    return _scheduler.get_card_retrievability(
        fsrs_card, current_datetime=datetime.now(_UTCTZ)
    )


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
        # M6 扩展：逐卡可提取率（兼容性新增字段，前端可忽略）
        "retrievability": round(get_retrievability(card), 3),
    }


def _to_review_log(card_id: int, item: object) -> ReviewLog:
    """把调用方日志条目（fsrs.ReviewLog 或含 rating/review_datetime[/review_duration] 的 dict）归一为 aware-UTC ReviewLog。"""
    if isinstance(item, ReviewLog):
        return item
    if isinstance(item, dict):
        rating, dt = item["rating"], item["review_datetime"]
        duration = item.get("review_duration")
    else:
        rating, dt = item.rating, item.review_datetime
        duration = getattr(item, "review_duration", None)
    if isinstance(dt, str):
        dt = datetime.fromisoformat(dt)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=_UTCTZ)
    return ReviewLog(
        card_id=card_id,
        rating=Rating(rating),
        review_datetime=dt,
        review_duration=duration,
    )


async def reschedule_card(
    db: AsyncSession,
    card_id: int,
    review_logs: Sequence,
) -> FsrsCard:
    """用该卡历史复习日志重放，按当前 Scheduler 重建调度（旧算法迁移/批量导入）。

    review_logs 每条可为 fsrs.ReviewLog，或含 rating/review_datetime[/review_duration] 的 dict。
    重放逻辑复用 Scheduler.reschedule_card（日志乱序亦正确）。
    """
    card = await db.get(FsrsCard, card_id)
    if card is None:
        raise NotFoundError("卡片不存在")
    logs = [_to_review_log(card_id, item) for item in review_logs]
    fsrs_card = _to_fsrs(card)
    rescheduled = _scheduler.reschedule_card(fsrs_card, logs)
    _apply_fsrs(card, rescheduled)
    await db.commit()
    await db.refresh(card)
    return card


async def reschedule_cards(
    db: AsyncSession,
    topic: str | None = None,
    logs_map: dict[int, Sequence] | None = None,
) -> dict:
    """批量迁移重排：可选按 topic 过滤；logs_map 形如 {card_id: [log, ...]}。

    无日志的卡跳过（Scheduler.reschedule_card 需完整历史才能重建 due）。
    返回 {total, rescheduled, skipped} 汇总。
    """
    query = select(FsrsCard)
    if topic:
        query = query.where(FsrsCard.topic == topic)
    cards = (await db.execute(query)).scalars().all()
    logs_map = logs_map or {}
    rescheduled = 0
    skipped = 0
    for card in cards:
        logs = logs_map.get(card.id)
        if not logs:
            skipped += 1
            continue
        await reschedule_card(db, card.id, logs)
        rescheduled += 1
    return {"total": len(cards), "rescheduled": rescheduled, "skipped": skipped}
