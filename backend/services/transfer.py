"""迁移探针服务（Feynman-Loop TransferProbe 设计）。

① 生成：基于盲区画像，让 LLM 出一个"换了应用场景"的新题。
   门控（升级自 Feynman-Loop loop.py TRANSFER_GATE）：费曼理解度 <0.6 时，
   探针返回提示不测迁移——基础复述不过关，测迁移没有意义（Decision 12）。
② 判卷：证据化评分（复用 quiz_grader），判断是否应用了盲区教训。
③ 弱链重排（升级自 Feynman-Loop loop.py record_transfer_result）：迁移得分弱时，
   按 min(理解度, 迁移得分) 作为有效理解度把复习 due 拉近——弱者决定下次复习时机。
④ 记录 TransferAttempt，多次复测形成改善曲线。
"""

from __future__ import annotations

import json
import logging
import re

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from models.blindspot import BlindspotProfile
from models.fsrs import FsrsCard
from models.skill import MasteryScore
from models.transfer import TransferAttempt
from services.fsrs_service import utc_now
from services.gated_schedule import compute_next_due
from services.llm.client import LLMClient
from services.quiz_grader import verify_quotes

logger = logging.getLogger(__name__)

# 迁移门控（升级自 Feynman-Loop loop.py）：理解度 <0.6 不测迁移，先回炉复述。
TRANSFER_GATE = 0.6
# 弱链门槛（升级自 Feynman-Loop loop.py REMEDIATION_GATE）：迁移得分 <0.6 视为弱，按弱链重排复习 due。
REMEDIATION_GATE = 0.6


def _blindspot_topics(blindspot: BlindspotProfile) -> set[str]:
    """盲区证据里关联的主题集合（迁移/理解度查询的锚点）。"""
    topics: set[str] = set()
    for e in (blindspot.evidence or []):
        if isinstance(e, dict):
            t = str(e.get("topic", "") or "").strip()
            if t:
                topics.add(t)
    return topics


async def blindspot_understanding(db: AsyncSession, blindspot: BlindspotProfile) -> float | None:
    """盲区相关主题的费曼理解度：最新一次 feynman 评估得分，多主题取最高。

    与 Feynman-Loop Decision 12 一致：迁移门控看的是"能否复述"（讲回去评估），
    而非选择题答对率——选择题答错不代表不会复述，所以不据此拦截。
    无 feynman 记录返回 None（没有复述证据就不拦截）。
    """
    topics = _blindspot_topics(blindspot)
    if not topics:
        return None
    rows = (
        await db.execute(
            select(MasteryScore)
            .where(MasteryScore.source == "feynman", MasteryScore.topic.in_(topics))
            .order_by(MasteryScore.id)
        )
    ).scalars().all()
    latest: dict[str, float] = {}
    for r in rows:
        latest[r.topic] = r.score or 0.0  # 按 id 升序，最后一次覆盖
    return max(latest.values()) if latest else None


def _gate_hint(title: str, understanding: float) -> str:
    """门控提示：理解度不过关时返回提示而非迁移测试题（不测迁移）。"""
    return (
        f"【提示】在「{title}」这个盲区上，你的费曼理解度还不够（{understanding:.2f} "
        f"< {TRANSFER_GATE:.1f}），暂不适合做迁移测试。先回到资料/笔记把概念讲清楚，再来做迁移题。"
    )


async def _pull_weak_link_cards(
    db: AsyncSession,
    blindspot: BlindspotProfile,
    transfer_score: float,
    *,
    understanding: float | None,
) -> int:
    """弱链重排（升级自 Feynman-Loop loop.py record_transfer_result）。

    迁移弱时，以 min(理解度, 迁移得分) 为有效理解度把相关主题复习卡 due 拉近——
    弱者决定下次复习时机。只提前不延后（FSRS 的 due 是上界，尊重其语义）。
    返回被拉近的卡片数。
    """
    topics = _blindspot_topics(blindspot)
    if not topics:
        return 0
    effective = min(understanding, transfer_score) if understanding is not None else transfer_score
    now = utc_now()
    desired = compute_next_due(effective, now=now)
    rows = (
        await db.execute(select(FsrsCard).where(FsrsCard.topic.in_(topics)))
    ).scalars().all()
    pulled = 0
    for card in rows:
        if card.due_date is not None and card.due_date > desired:
            card.due_date = desired
            pulled += 1
    return pulled


_PROBE_PROMPT = """基于下面的学习盲区画像，出一道「迁移应用」题：
给学习者一个与之前不同的新场景，考验他能否应用对盲区教训的理解，而不是复述概念。
只输出 JSON：{{"question": "新场景应用题（带具体情境）"}}

盲区：{blindspot}
严重度：{severity}
证据示例：{evidence}
"""

_GRADE_PROMPT = """判断用户的迁移应用题作答是否应用了「{blindspot}」的教训（避开该认知缺口）。
只输出 JSON：
{{"score_points": [{{"point": "是否体现对盲区的认识", "quote": "作答原文中的逐字引用", "score": 0或1, "max": 1}}], "feedback": "一句话评语"}}
作答：{answer}
"""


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


async def generate_probe(
    db: AsyncSession,
    blindspot: BlindspotProfile,
    llm_client: LLMClient | None = None,
    *,
    understanding: float | None = None,
) -> str:
    """生成一道迁移应用题（新场景）。无 LLM 时模板。

    门控（升级自 Feynman-Loop loop.py TRANSFER_GATE）：费曼理解度 <0.6 时返回提示
    （先回炉复述，不测迁移）。`understanding` 可由调用方预取复用；不传则内部查询。
    """
    if understanding is None:
        understanding = await blindspot_understanding(db, blindspot)
    if understanding is not None and understanding < TRANSFER_GATE:
        return _gate_hint(blindspot.title, understanding)

    evidence_txt = "；".join(str(e.get("question", e.get("reason", ""))) for e in (blindspot.evidence or [])[:3])
    prompt = _PROBE_PROMPT.format(
        blindspot=blindspot.description,
        severity=blindspot.severity,
        evidence=evidence_txt,
    )
    if llm_client is not None:
        try:
            content, _ = await llm_client.chat(
                [
                    {"role": "system", "content": "你是结构化 JSON 输出器，只输出 JSON。"},
                    {"role": "user", "content": prompt},
                ],
                temperature=0.7,
            )
            data = _extract_json(content)
            q = str(data.get("question", ""))
            if q:
                return q
        except Exception as e:  # noqa: BLE001
            logger.warning("迁移探针生成失败: %s", e)

    return (
        f"【迁移应用】在「{blindspot.title}」这个盲区上，换一个你之前没遇到过的具体场景"
        f"（结合你自己的学习内容），说明你会怎么做才能避开这个缺口，并解释为什么。"
    )


async def grade_probe(
    db: AsyncSession,
    blindspot: BlindspotProfile,
    question: str,
    user_answer: str,
    llm_client: LLMClient | None = None,
) -> TransferAttempt:
    """判卷迁移题：证据化评分 → 记录 TransferAttempt。"""
    score = 0.5  # 无 LLM 中性
    feedback = "未配置 LLM，无法证据化判卷。"
    failures = 0
    evaluated_by = "code"

    if llm_client is not None:
        prompt = _GRADE_PROMPT.format(blindspot=blindspot.title, answer=user_answer[:1500])
        try:
            content, _ = await llm_client.chat(
                [
                    {"role": "system", "content": "你是结构化 JSON 输出器，只输出 JSON。"},
                    {"role": "user", "content": prompt},
                ],
                temperature=0,
            )
            data = _extract_json(content)
            points = data.get("score_points", [])
            if points:
                points, failures = verify_quotes(points, user_answer)
                total_max = sum(float(p.get("max", 1)) for p in points)
                score = sum(float(p.get("score", 0)) for p in points) / total_max if total_max else 0.0
                feedback = str(data.get("feedback", "已判卷"))
                evaluated_by = "llm"
        except Exception as e:  # noqa: BLE001
            logger.warning("迁移判卷失败: %s", e)

    # 弱链重排（升级自 Feynman-Loop record_transfer_result）：真实评分且迁移弱时，
    # 按 min(理解度, 迁移得分) 把相关主题复习卡 due 拉近。中性 0.5（无 LLM）不驱动调度。
    if score < REMEDIATION_GATE and evaluated_by == "llm":
        try:
            understanding = await blindspot_understanding(db, blindspot)
            await _pull_weak_link_cards(db, blindspot, score, understanding=understanding)
        except Exception as e:  # noqa: BLE001
            logger.warning("弱链重排复习 due 失败: %s", e)

    attempt = TransferAttempt(
        blindspot_id=blindspot.id,
        question=question,
        user_answer=user_answer,
        score=score,
        evaluated_by=evaluated_by,
    )
    db.add(attempt)
    await db.commit()
    await db.refresh(attempt)

    attempt.feedback = feedback  # 附加展示字段（不入库）
    attempt.evidence_failures = failures
    return attempt
