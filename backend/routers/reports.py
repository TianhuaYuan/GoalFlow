"""复盘（/api/reports）：每日复盘 + 每周周报（周报触发策略演化）。"""

from __future__ import annotations

from datetime import date, datetime

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from core.database import get_db
from models.blindspot import BlindspotProfile
from models.fsrs import FsrsCard
from models.quiz import QuizAttempt
from models.skill import SkillTopic
from models.target import LearningTask
from services.meta_coach import evolve_policy

router = APIRouter(prefix="/reports")


@router.get("/daily")
async def daily_report(db: AsyncSession = Depends(get_db)):
    """每日复盘：今日表现 + 明日建议。"""
    today = date.today()
    start = datetime(today.year, today.month, today.day)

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
        "date": today.isoformat(),
        "tasks_done": int(tasks_done),
        "attempts": int(attempts_today),
        "correct_rate": round(correct_today / attempts_today, 2) if attempts_today else None,
        "reviews": int(reviews_today),
        "weak_topics": [t.name for t in weak],
        "blindspot_count": int(blindspots),
        "suggestions": suggestions,
    }


@router.get("/trend")
async def trend(days: int = 14, db: AsyncSession = Depends(get_db)):
    """学习趋势：最近 N 天每天答题/正确率/复习/任务完成数（统计趋势）。"""
    from collections import defaultdict

    days = max(3, min(days, 60))
    since = datetime.now() - __import__("datetime").timedelta(days=days - 1)
    day_start = datetime(since.year, since.month, since.day)

    attempts = (await db.execute(select(QuizAttempt).where(QuizAttempt.created_at >= day_start))).scalars().all()
    reviews = (await db.execute(select(FsrsCard).where(FsrsCard.last_review >= day_start))).scalars().all()
    tasks = (await db.execute(select(LearningTask).where(LearningTask.completed_at >= day_start))).scalars().all()

    by_day: dict[str, dict] = {}
    for i in range(days):
        d = (day_start + __import__("datetime").timedelta(days=i)).date()
        by_day[d.isoformat()] = {"attempts": 0, "correct": 0, "reviews": 0, "tasks_done": 0}

    for a in attempts:
        d = a.created_at.date().isoformat()
        if d in by_day:
            by_day[d]["attempts"] += 1
            if a.is_correct:
                by_day[d]["correct"] += 1
    for r in reviews:
        d = r.last_review.date().isoformat()
        if d in by_day:
            by_day[d]["reviews"] += 1
    for t in tasks:
        d = t.completed_at.date().isoformat()
        if d in by_day:
            by_day[d]["tasks_done"] += 1

    points = []
    for d, v in by_day.items():
        v["date"] = d
        v["correct_rate"] = round(v["correct"] / v["attempts"], 2) if v["attempts"] else None
        v.pop("correct")
        points.append(v)
    return {"points": points}


@router.get("/weekly")
async def weekly_report(db: AsyncSession = Depends(get_db)):
    """每周周报：汇总 + 触发 Meta-Coach 策略演化。"""
    total_attempts = (await db.execute(select(func.count()).select_from(QuizAttempt))).scalar_one()
    total_correct = (
        await db.execute(select(func.count()).select_from(QuizAttempt).where(QuizAttempt.is_correct == True))  # noqa: E712
    ).scalar_one()
    weak = (await db.execute(select(func.count()).select_from(SkillTopic).where(SkillTopic.status == "weak"))).scalar_one()
    blindspots = (await db.execute(select(func.count()).select_from(BlindspotProfile))).scalar_one()
    reviews = (await db.execute(select(func.count()).select_from(FsrsCard))).scalar_one()
    avg_mastery_row = await db.execute(select(func.avg(SkillTopic.current_mastery)))
    avg_mastery = avg_mastery_row.scalar_one() or 0.0

    # 触发策略演化
    new_policy = await evolve_policy(db)

    return {
        "period": "week",
        "total_attempts": int(total_attempts),
        "correct_rate": round(total_correct / total_attempts, 2) if total_attempts else None,
        "weak_count": int(weak),
        "blindspot_count": int(blindspots),
        "review_cards": int(reviews),
        "avg_mastery": round(float(avg_mastery), 2),
        "policy_evolved": {
            "version": new_policy.version,
            "rationale": new_policy.rationale,
            "content": new_policy.content,
        },
    }
