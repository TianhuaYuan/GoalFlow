"""Meta-Coach 自我进化（Reflexion 三阶段：反思 → 演化 → 新版本）。

借鉴 tutor-mcp 的设计：教学策略参数化 + 版本化（可回滚）+ 元认知循环。
- LLM 可用：反思近期数据，给出策略改进（JSON）
- 无 LLM：规则演化（数据驱动的确定性策略调整）
- 落库 coach_policies：旧版本归档，新版本 active
"""

from __future__ import annotations

import json
import logging
import re
from datetime import date, datetime

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from models.fsrs import FsrsCard
from models.policy import CoachPolicy
from models.quiz import QuizAttempt
from models.skill import SkillTopic
from services.llm.client import LLMClient

logger = logging.getLogger(__name__)

DEFAULT_POLICY = {
    "task_volume_per_day": 3,   # 每日任务量
    "review_frequency": 2,       # 每日复习次数
    "strengthen_multiplier": 1,  # 弱项任务加密倍率
    "quiz_per_week": 3,          # 每周自测次数
}


def _extract_json(text: str) -> dict:
    text = text.strip()
    fence = re.search(r"```(?:json)?\s*(.*?)```", text, re.DOTALL)
    if fence:
        text = fence.group(1).strip()
    start = text.find("{")
    end = text.rfind("}")
    if start == -1 or end == -1 or end <= start:
        raise ValueError("未找到 JSON")
    return json.loads(text[start : end + 1])


async def _collect_stats(db: AsyncSession) -> dict:
    """收集近期学习数据（驱动演化）。"""
    total = (await db.execute(select(func.count()).select_from(QuizAttempt))).scalar_one()
    correct = (
        await db.execute(select(func.count()).select_from(QuizAttempt).where(QuizAttempt.is_correct == True))  # noqa: E712
    ).scalar_one()
    weak = (
        await db.execute(select(func.count()).select_from(SkillTopic).where(SkillTopic.status == "weak"))
    ).scalar_one()
    topics = (await db.execute(select(SkillTopic))).scalars().all()
    avg_mastery = (sum(t.current_mastery for t in topics) / len(topics)) if topics else 0.0
    due = (
        await db.execute(select(func.count()).select_from(FsrsCard).where(FsrsCard.due_date <= datetime.utcnow()))
    ).scalar_one()
    return {
        "total_attempts": int(total),
        "correct_rate": round(correct / total, 3) if total else 0.0,
        "weak_count": int(weak),
        "avg_mastery": round(avg_mastery, 3),
        "due_review_cards": int(due),
        "topic_count": len(topics),
    }


def _rule_based_evolve(stats: dict) -> dict:
    """确定性演化（无 LLM）：基于统计数据调整策略参数。"""
    policy = dict(DEFAULT_POLICY)
    rationale: list[str] = []
    if stats["correct_rate"] < 0.5 and stats["total_attempts"] > 0:
        policy["task_volume_per_day"] = max(1, policy["task_volume_per_day"] - 1)
        rationale.append("答对率低，降低每日任务量")
    elif stats["correct_rate"] > 0.8 and stats["total_attempts"] > 10:
        policy["task_volume_per_day"] += 1
        rationale.append("答对率高，可增加任务量")
    if stats["weak_count"] >= 2:
        policy["strengthen_multiplier"] = min(3, policy["strengthen_multiplier"] + 1)
        rationale.append("弱项较多，加强任务加密")
    if stats["due_review_cards"] > 10:
        policy["review_frequency"] = min(5, policy["review_frequency"] + 1)
        rationale.append("复习积压，提高复习频率")
    if stats["avg_mastery"] >= 0.8 and stats["weak_count"] == 0:
        policy["quiz_per_week"] = min(5, policy["quiz_per_week"] + 1)
        rationale.append("整体掌握度高，增加自测强度")
    return policy, "；".join(rationale) or "数据正常，维持当前策略"


async def evolve_policy(
    db: AsyncSession,
    llm_client: LLMClient | None = None,
) -> CoachPolicy:
    """Reflexion 演化：产出新版本策略并激活。"""
    stats = await _collect_stats(db)

    current_result = await db.execute(
        select(CoachPolicy).where(CoachPolicy.status == "active").order_by(CoachPolicy.version.desc())
    )
    current = current_result.scalars().first()
    current_policy = current.content if current else DEFAULT_POLICY

    rationale = ""
    suggested = dict(current_policy)
    used_llm = False

    if llm_client is not None:
        prompt = (
            "你是学习教练。基于近期学习数据反思并改进教学策略。只输出 JSON：\n"
            '{"rationale": "反思一句话", "suggested_policy": {"task_volume_per_day": 整数, '
            '"review_frequency": 整数, "strengthen_multiplier": 整数, "quiz_per_week": 整数}}\n\n'
            f"当前策略：{json.dumps(current_policy, ensure_ascii=False)}\n"
            f"近期数据：{json.dumps(stats, ensure_ascii=False)}"
        )
        try:
            content, _ = await llm_client.chat(
                [
                    {"role": "system", "content": "你是结构化 JSON 输出器，只输出 JSON。"},
                    {"role": "user", "content": prompt},
                ],
                temperature=0.4,
            )
            data = _extract_json(content)
            rationale = str(data.get("rationale", ""))
            suggested = data.get("suggested_policy", {})
            used_llm = True
        except Exception as e:  # noqa: BLE001
            logger.warning("LLM 策略演化失败，走规则: %s", e)

    if not used_llm:
        suggested, rationale = _rule_based_evolve(stats)

    # 归档旧版本，激活新版本
    if current is not None:
        current.status = "archived"
    version = (current.version + 1) if current else 1
    new_policy = CoachPolicy(
        name="learning",
        content=suggested,
        version=version,
        status="active",
        rationale=rationale,
    )
    db.add(new_policy)
    await db.commit()
    await db.refresh(new_policy)
    return new_policy
