"""自适应闭环（M4 灵魂）：判卷结果 → 掌握度更新 → 弱项回灌任务加密。

规则全部确定性（不依赖 LLM）。深化（参考 tutor-mcp mastery_status 门控设计）：
- 答对(score≥0.8)：掌握度 +0.15；答错(<0.6)：-0.15 并标记 weak；中等 +0.05
- **0.95 门控**：掌握度 ≥0.95 且最近答对 → status=mastered（tutor-mcp 的掌握度判定）
- **时间衰减**：距上次答题超过 7 天，掌握度衰减 10%（借鉴遗忘曲线概念）
- weak 主题：相关未完成任务 importance+1（任务加密）
"""

from __future__ import annotations

import logging
from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from models.quiz import QuizAttempt
from models.skill import MasteryScore, SkillTopic
from models.target import LearningTask

logger = logging.getLogger(__name__)

MASTERY_STEP = 0.15
MASTERY_SLIGHT = 0.05
PASS_THRESHOLD = 0.8
WEAK_THRESHOLD = 0.6
MASTERED_THRESHOLD = 0.95  # tutor-mcp 0.95 掌握度门控
DECAY_AFTER_DAYS = 7
DECAY_FACTOR = 0.9


async def _get_or_create_topic(db: AsyncSession, topic: str) -> SkillTopic:
    result = await db.execute(select(SkillTopic).where(SkillTopic.name == topic))
    skill = result.scalars().first()
    if skill is None:
        skill = SkillTopic(name=topic, current_mastery=0.0, status="learning")
        db.add(skill)
        await db.flush()
    return skill


async def apply_adaptive(
    db: AsyncSession,
    *,
    topic: str,
    score: float,
    source: str = "quiz",
    question_id: int | None = None,
    exclude_attempt_id: int | None = None,
) -> dict:
    """判卷后统一回灌：掌握度快照 + skill_topic 更新 + 弱项任务加密。

    Returns:
        {"mastery_before", "mastery_after", "skill_status", "strengthened_task_ids"}
    """
    skill = await _get_or_create_topic(db, topic)
    before = skill.current_mastery

    # 0. 时间衰减：距"本次之前"最近答题超过阈值，掌握度按遗忘曲线衰减
    decay_stmt = select(QuizAttempt).where(QuizAttempt.topic == topic)
    if exclude_attempt_id is not None:
        decay_stmt = decay_stmt.where(QuizAttempt.id != exclude_attempt_id)
    last_attempt = (
        await db.execute(decay_stmt.order_by(QuizAttempt.id.desc()).limit(1))
    ).scalars().first()
    if last_attempt is not None and last_attempt.created_at is not None:
        gap_days = (datetime.now() - last_attempt.created_at.replace(tzinfo=None)).days
        if gap_days >= DECAY_AFTER_DAYS:
            skill.current_mastery = round(skill.current_mastery * DECAY_FACTOR, 3)

    # 1. 掌握度更新
    if score >= PASS_THRESHOLD:
        skill.current_mastery = min(1.0, skill.current_mastery + MASTERY_STEP)
    elif score >= WEAK_THRESHOLD:
        skill.current_mastery = min(1.0, skill.current_mastery + MASTERY_SLIGHT)
    else:
        skill.current_mastery = max(0.0, skill.current_mastery - MASTERY_STEP)

    # 2. 状态判定（tutor-mcp mastery_status 门控）
    if score < WEAK_THRESHOLD:
        skill.status = "weak"
        skill.adjust_reason = f"{source} 判卷得分 {score:.2f}，低于阈值 {WEAK_THRESHOLD}，判定为弱项"
    elif skill.current_mastery >= MASTERED_THRESHOLD:
        skill.status = "mastered"
        skill.adjust_reason = f"掌握度达到 {MASTERED_THRESHOLD} 门控，判定为已掌握"
    elif skill.status == "weak" and score >= PASS_THRESHOLD:
        skill.status = "learning"  # 连续答对回血

    # 3. 任务加密：weak 主题下，相关未完成任务 importance+1
    strengthened: list[int] = []
    if skill.status == "weak":
        tasks = (
            await db.execute(
                select(LearningTask).where(
                    LearningTask.status.in_(["todo", "doing"]),
                    LearningTask.title.contains(topic[:6]) | LearningTask.description.contains(topic[:6]),
                )
            )
        ).scalars().all()
        for task in tasks:
            task.importance = (task.importance or 0) + 1
            strengthened.append(task.id)

    # 4. 掌握度快照
    snap = MasteryScore(
        topic=topic,
        score=score,
        dim_scores={"score": score, "mastery": skill.current_mastery},
        verdict=skill.status,
        source=source,
    )
    db.add(snap)
    await db.commit()

    return {
        "mastery_before": round(before, 3),
        "mastery_after": round(skill.current_mastery, 3),
        "skill_status": skill.status,
        "strengthened_task_ids": strengthened,
    }
