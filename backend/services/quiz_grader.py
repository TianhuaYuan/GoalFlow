"""判卷服务：证据化评分（Feynman-Loop 启发）。

LLM 只产出得分点（每点含用户答案逐字引用），总分由代码计算：
score = Σ(point.score) / Σ(point.max)。防 LLM 判官放水。
无 LLM / 解析失败时降级：选择题规则比对，简答题标中性待人工。
"""

from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass, field

from models.quiz import QuizQuestion
from services.llm.client import LLMClient

logger = logging.getLogger(__name__)

_GRADER_PROMPT = """你是严格公正的阅卷老师。根据标准答案评估用户答案，输出得分点。
只输出 JSON，不要解释：
{{"score_points": [
  {{"point": "得分点描述", "quote": "用户答案中支持该点的逐字引用（无则空串）", "score": 0或1, "max": 1}}
], "feedback": "一句话评语"}}
要求：
- 2-4 个得分点，覆盖关键概念/逻辑/细节
- 每个得分点必须 quote 用户答案原文，禁止空泛或臆造
- 用户答非所问或全错时，各点 score=0

标准答案：{answer}
用户答案：{user_answer}
"""


@dataclass
class GradeResult:
    score: float  # 0-1
    feedback: str
    evaluated_by: str  # llm / code
    score_points: list[dict] = field(default_factory=list)
    evidence_failures: int = 0  # 声称引用但代码找不到的次数（已降级）


def score_from_points(points: list[dict]) -> float:
    """由代码计算总分：Σscore / Σmax。防 LLM 直接给分放水。"""
    total_max = sum(float(p.get("max", 1)) for p in points)
    if total_max <= 0:
        return 0.0
    return sum(float(p.get("score", 0)) for p in points) / total_max


def _normalize(text: str) -> str:
    """规范化文本用于引用校验（去空白/常见标点）。"""
    import re

    return re.sub(r"[\s，。！？、；：,.!?;:'\"‘’“”（）()\[\]]", "", text or "")


def verify_quotes(points: list[dict], source_text: str) -> tuple[list[dict], int]:
    """证据校验（Feynman-Loop 信任设计）：每个得分点的 quote 必须能在 source_text
    中找到（规范化子串匹配），找不到则该点降级为 0 分并计入 evidence_failures。
    防 LLM 编造引用放水。
    """
    src = _normalize(source_text)
    verified: list[dict] = []
    failures = 0
    for p in points:
        quote = str(p.get("quote", "")).strip()
        if quote and _normalize(quote) not in src:
            p["score"] = 0
            failures += 1
        verified.append(p)
    return verified, failures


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


def _code_grade(question: QuizQuestion, user_answer: str) -> GradeResult:
    """确定性降级判卷：选择题答案比对，简答题中性待人工。"""
    if question.options:
        correct = question.answer.strip().lower()
        ua = user_answer.strip().lower()
        # 兼容用户输入 "A" / "A)" / "a) 文本" 等
        letter = re.match(r"^[a-dA-D1-4]", ua)
        if letter:
            ua = letter.group(0).lower()
        is_correct = ua == correct
        return GradeResult(
            score=1.0 if is_correct else 0.0,
            feedback="答对了！" if is_correct else "答错了，请复习后重做。",
            evaluated_by="code",
        )
    return GradeResult(
        score=0.5,
        feedback="简答题在未配置 LLM 时无法自动判卷，请人工评估。",
        evaluated_by="code",
    )


async def grade(
    question: QuizQuestion,
    user_answer: str,
    llm_client: LLMClient | None = None,
) -> GradeResult:
    """判卷：LLM 证据化评分，失败降级到规则。"""
    if llm_client is not None:
        prompt = _GRADER_PROMPT.format(answer=question.answer, user_answer=user_answer)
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
                # 证据校验：quote 找不到则降级该点（防编造引用放水）
                points, failures = verify_quotes(points, user_answer)
                score = score_from_points(points)
                feedback = data.get("feedback", "已判卷")
                return GradeResult(
                    score=score,
                    feedback=feedback,
                    evaluated_by="llm",
                    score_points=points,
                    evidence_failures=failures,
                )
        except Exception as e:  # noqa: BLE001
            logger.warning("LLM 判卷失败，降级规则: %s", e)

    return _code_grade(question, user_answer)
