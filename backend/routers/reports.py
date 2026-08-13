"""复盘（/api/reports）：每日复盘。"""

from __future__ import annotations

from datetime import date, datetime, time, timezone

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from core.database import get_db
from models.blindspot import BlindspotProfile
from models.fsrs import FsrsCard
from models.quiz import QuizAttempt
from models.skill import SkillTopic
from models.target import LearningTask

router = APIRouter(prefix="/reports")


@router.get("/daily")
async def daily_report(db: AsyncSession = Depends(get_db)):
    """每日复盘：今日表现 + 明日建议。

    时区处理：QuizAttempt.created_at / FsrsCard.last_review 由 server_default=func.now()
    写入 UTC；本地时区偏移由环境决定，这里以「UTC 日界」对齐所有事件源，
    与 services/fsrs_service.utc_now 保持一致，避免 UTC+8 凌晨数据计入前一天。
    """
    now = datetime.now(timezone.utc)
    start = datetime.combine(now.date(), time.min, tzinfo=timezone.utc)

    tasks_done = (
        await db.execute(
            select(func.count())
            .select_from(LearningTask)
            .where(LearningTask.completed_at >= start, LearningTask.status == "done")
        )
    ).scalar_one()
    attempts_today = (
        await db.execute(select(func.count()).select_from(QuizAttempt).where(QuizAttempt.created_at >= start))
    ).scalar_one()
    correct_today = (
        await db.execute(
            select(func.count())
            .select_from(QuizAttempt)
            .where(QuizAttempt.created_at >= start, QuizAttempt.is_correct == True)  # noqa: E712
        )
    ).scalar_one()
    reviews_today = (
        await db.execute(select(func.count()).select_from(FsrsCard).where(FsrsCard.last_review >= start))
    ).scalar_one()
    weak = (await db.execute(select(SkillTopic).where(SkillTopic.status == "weak"))).scalars().all()
    blindspots = (await db.execute(select(func.count()).select_from(BlindspotProfile))).scalar_one()

    # 明日建议（规则）
    suggestions: list[str] = []
    if weak:
        suggestions.append(f"针对薄弱点「{'、'.join(t.name for t in weak[:3])}」安排专项练习")
    if blindspots:
        suggestions.append(f"有 {blindspots} 个盲区画像，建议做一次 MRI 分析后的专项训练")
    if tasks_done == 0:
        suggestions.append("今天还没有完成任务，从一个小任务开始")
    if not suggestions:
        suggestions.append("保持节奏，明天完成剩余任务并做一次复习")

    return {
        "date": now.date().isoformat(),
        "tasks_done": int(tasks_done),
        "attempts": int(attempts_today),
        "correct_rate": round(correct_today / attempts_today, 2) if attempts_today else None,
        "reviews": int(reviews_today),
        "weak_topics": [t.name for t in weak],
        "blindspot_count": int(blindspots),
        "suggestions": suggestions,
    }
