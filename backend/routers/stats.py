"""激励与统计（/api/stats）：连续打卡 streak、成就徽章、专注计时。"""

from __future__ import annotations

from datetime import date, datetime, timedelta

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from core.database import get_db
from models.blindspot import BlindspotProfile
from models.incentive import FocusSession
from models.quiz import QuizAttempt
from models.skill import SkillTopic
from models.target import LearningPlan, LearningTask
from services.learning_loop import record_learning_event

router = APIRouter(prefix="/stats")


async def _streak(db: AsyncSession) -> int:
    """连续打卡天数：从今天往回数，完成任务日期集合里有连续的日子。"""
    result = await db.execute(
        select(LearningTask.completed_at).where(LearningTask.completed_at.isnot(None))
    )
    days = {ts.date() for ts in result.scalars() if ts is not None}
    streak = 0
    day = date.today()
    while day in days:
        streak += 1
        day -= timedelta(days=1)
    return streak


async def _badges(db: AsyncSession, streak: int) -> list[dict]:
    """成就徽章：基于数据规则的确定性判定。"""
    badges: list[dict] = []

    attempts = (await db.execute(select(func.count()).select_from(QuizAttempt))).scalar_one()
    correct = (
        await db.execute(select(func.count()).select_from(QuizAttempt).where(QuizAttempt.is_correct == True))  # noqa: E712
    ).scalar_one()
    plans = (await db.execute(select(func.count()).select_from(LearningPlan))).scalar_one()
    active_plans = (
        await db.execute(select(func.count()).select_from(LearningPlan).where(LearningPlan.status == "active"))
    ).scalar_one()
    blindspots = (await db.execute(select(func.count()).select_from(BlindspotProfile))).scalar_one()
    focus_min = (
        await db.execute(select(func.sum(FocusSession.duration_seconds)).select_from(FocusSession))
    ).scalar_one() or 0
    mastered = (
        await db.execute(select(func.count()).select_from(SkillTopic).where(SkillTopic.status == "mastered"))
    ).scalar_one()

    rules = [
        ("first_answer", "初次作答", "完成第一次自测", int(attempts) >= 1),
        ("five_correct", "五连对", "累计答对 5 题", int(correct) >= 5),
        ("plan_generated", "路线设计师", "生成第一条学习路线", int(plans) >= 1),
        ("plan_approved", "决策者", "审批生效学习计划", int(active_plans) >= 1),
        ("blindspot_found", "认知洞察", "识别出认知盲区", int(blindspots) >= 1),
        ("mastery_80", "精通者", "任一主题掌握度达标", int(mastered) >= 1),
        ("focus_60", "深度专注", "累计专注 60 分钟", int(focus_min) >= 3600),
        ("streak_7", "七日坚持", "连续打卡 7 天", streak >= 7),
    ]
    for key, name, desc, unlocked in rules:
        badges.append({"key": key, "name": name, "description": desc, "unlocked": unlocked})
    return badges


@router.get("")
async def stats(db: AsyncSession = Depends(get_db)):
    """激励总览：连续打卡 + 徽章 + 专注统计。"""
    streak = await _streak(db)
    badges = await _badges(db, streak)
    focus_total = (
        await db.execute(select(func.sum(FocusSession.duration_seconds)).select_from(FocusSession))
    ).scalar_one() or 0
    focus_sessions = (await db.execute(select(func.count()).select_from(FocusSession))).scalar_one()
    return {
        "streak": streak,
        "badges": badges,
        "unlocked_count": sum(1 for b in badges if b["unlocked"]),
        "focus_total_seconds": int(focus_total),
        "focus_sessions": int(focus_sessions),
    }


@router.post("/focus")
async def record_focus(seconds: int, db: AsyncSession = Depends(get_db)):
    """记录一次专注计时（秒）。"""
    if seconds <= 0 or seconds > 8 * 3600:
        return {"ok": False, "message": "无效时长"}
    session = FocusSession(duration_seconds=seconds)
    db.add(session)
    await record_learning_event(
        db,
        event_type="focus.recorded",
        source="focus_timer",
        payload={"duration_seconds": seconds},
    )
    await db.commit()
    return {"ok": True, "recorded_seconds": seconds}
