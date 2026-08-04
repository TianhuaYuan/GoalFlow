"""迁移探针服务（Feynman-Loop TransferProbe 设计）。

① 生成：基于盲区画像，让 LLM 出一个"换了应用场景"的新题
② 判卷：证据化评分（复用 quiz_grader），判断是否应用了盲区教训
③ 记录 TransferAttempt，多次复测形成改善曲线
"""

from __future__ import annotations

import json
import logging
import re

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from models.blindspot import BlindspotProfile
from models.transfer import TransferAttempt
from services.llm.client import LLMClient
from services.quiz_grader import verify_quotes

logger = logging.getLogger(__name__)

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
) -> str:
    """生成一道迁移应用题（新场景）。无 LLM 时模板。"""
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
