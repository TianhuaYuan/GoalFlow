"""自测题生成：LLM 生成结构化题目，失败降级到模板。

题目落库用 topic + question 前缀做幂等（重复生成不重复入库）。
"""

from __future__ import annotations

import json
import logging
import re

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from models.quiz import QuizQuestion
from services.llm.client import LLMClient

logger = logging.getLogger(__name__)

_GEN_PROMPT = """你是出题老师。为知识点「{topic}」生成 {count} 道自测题。
只输出 JSON 数组，不要解释：
[{{"topic":"{topic}","question":"题目","options":["A. ...","B. ...","C. ...","D. ..."],"answer":"A","explanation":"解析","difficulty":1}}]
要求：
- options 必须是长度 2-4 的字符串数组（选择题）；主观题可 options 为 null 且 answer 为参考答案
- difficulty 1-3
"""


def _template_questions(topic: str, count: int) -> list[dict]:
    """确定性 fallback 题目（无 LLM 演示用）。"""
    return [
        {
            "topic": topic,
            "question": f"请用一句话解释什么是「{topic}」，并给出一个你熟悉的实际例子。",
            "options": None,
            "answer": f"能准确概括 {topic} 的核心定义，并提供一个贴合的实际例子。",
            "explanation": "这考察你对概念的本质理解与迁移能力（费曼式自测）。",
            "difficulty": 2,
        },
        {
            "topic": topic,
            "question": f"以下哪个选项最准确地描述了「{topic}」？",
            "options": ["A. 与 {topic} 无关的描述", f"B. {topic} 的核心特征", "C. 相反概念的特征", "D. 一个干扰项"],
            "answer": "B",
            "explanation": f"选项 B 准确概括了 {topic} 的核心特征。",
            "difficulty": 1,
        },
    ][:count]


def _extract_json_array(text: str) -> list[dict]:
    text = text.strip()
    fence = re.search(r"```(?:json)?\s*(.*?)```", text, re.DOTALL)
    if fence:
        text = fence.group(1).strip()
    start = text.find("[")
    end = text.rfind("]")
    if start == -1 or end == -1 or end <= start:
        raise ValueError("未找到 JSON 数组")
    return json.loads(text[start : end + 1])


async def generate_questions(
    db: AsyncSession,
    topic: str,
    count: int = 3,
    llm_client: LLMClient | None = None,
) -> list[QuizQuestion]:
    """生成并落库题目，返回新入库的题目列表（幂等去重）。"""
    if llm_client is not None:
        prompt = _GEN_PROMPT.format(topic=topic, count=count)
        try:
            content, _ = await llm_client.chat(
                [
                    {"role": "system", "content": "你是结构化 JSON 输出器，只输出 JSON 数组。"},
                    {"role": "user", "content": prompt},
                ],
                temperature=0.7,
            )
            raw = _extract_json_array(content)
        except Exception as e:  # noqa: BLE001
            logger.warning("LLM 出题失败，降级模板: %s", e)
            raw = _template_questions(topic, count)
    else:
        raw = _template_questions(topic, count)

    created: list[QuizQuestion] = []
    for item in raw[:count]:
        q_text = str(item.get("question", ""))
        if not q_text:
            continue
        # topic+question 幂等：同题不重复入库
        dup = (
            await db.execute(
                select(QuizQuestion).where(QuizQuestion.topic == topic, QuizQuestion.question == q_text)
            )
        ).scalars().first()
        if dup is not None:
            created.append(dup)
            continue
        q = QuizQuestion(
            topic=topic,
            question=q_text,
            options=item.get("options"),
            answer=str(item.get("answer", "")),
            explanation=str(item.get("explanation", "")),
            difficulty=int(item.get("difficulty", 1)),
        )
        db.add(q)
        created.append(q)

    await db.commit()
    for q in created:
        await db.refresh(q)
    return created
