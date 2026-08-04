"""费曼讲回去评估（文字 V1，证据化评分）。

借鉴 Feynman-Loop：LLM 只产出得分点（每点带讲解原文逐字引用），
总分由代码计算；同时标注暴露的费曼缺口（7 类，与 MRI 标签体系一致）。
未命中的得分点回灌 probe 追问（设计自 Feynman-Loop loop.py fold_verdicts：
缺口永远以追问形态呈现，绝不给缺失事实原文，防学习者照着答案游戏化复读）。
无 LLM 时中性评估（提示配置 provider）。
"""

from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass, field

from services.llm.client import LLMClient
from services.mri import GAP_CATEGORIES
from services.quiz_grader import verify_quotes

logger = logging.getLogger(__name__)

_FEYNMAN_PROMPT = """你是严格的学习评估老师。用户用费曼方法讲解一个概念（讲回去），
你判断他是否真正理解。输出得分点 + 暴露的认知缺口。
只输出 JSON，不要解释：
{{"score_points": [
  {{"point": "理解维度描述", "quote": "讲解原文中支持该点的逐字引用", "score": 0或1, "max": 1, "probe": "（可选）该点未命中时面向缺口的追问，绝不给答案原文"}}
], "gap_types": ["从候选选 0-2 个"], "feedback": "一句话评语"}}
候选缺口：{category_list}

讲解主题：{topic}
讲解内容：{explanation}
"""


@dataclass
class FeynmanResult:
    score: float
    feedback: str
    score_points: list[dict] = field(default_factory=list)
    gap_types: list[str] = field(default_factory=list)
    probes: list[dict] = field(default_factory=list)  # 未命中得分点的缺口追问（防游戏化）
    evaluated_by: str = "llm"
    evidence_failures: int = 0


def _build_probe(point: dict) -> str:
    """面向缺口追问（设计自 Feynman-Loop fold_verdicts：缺口以追问形态出现，永不给答案原文）。

    LLM 返回的 probe 优先；缺省用确定性模板——换个角度/例子再讲，不泄露缺失事实，
    防止学习者照着答案原文复读（游戏化）。
    """
    probe = str(point.get("probe", "") or "").strip()
    if probe:
        return probe
    dim = str(point.get("point", "") or "").strip() or "这个概念"
    return f"关于「{dim}」，你能不用刚才的说法、换个角度或例子再讲一遍吗？"


def _score_from_points(points: list[dict]) -> float:
    total_max = sum(float(p.get("max", 1)) for p in points)
    if total_max <= 0:
        return 0.0
    return sum(float(p.get("score", 0)) for p in points) / total_max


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


async def evaluate_feynman(
    topic: str,
    explanation: str,
    llm_client: LLMClient | None = None,
) -> FeynmanResult:
    """评估一次费曼讲回去。"""
    if llm_client is not None:
        cat_list = " / ".join(g["key"] for g in GAP_CATEGORIES)
        prompt = _FEYNMAN_PROMPT.format(
            category_list=cat_list,
            topic=topic,
            explanation=explanation[:1500],
        )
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
            gap_types = [g for g in data.get("gap_types", []) if g]
            if points:
                # 证据校验：quote 必须在讲解原文中找到，否则降级该点
                points, failures = verify_quotes(points, explanation)
                # probe 缺口回灌：未命中（score < max）的得分点生成追问，绝不回填答案原文
                probes = [
                    {"point": str(p.get("point", "")), "probe": _build_probe(p)}
                    for p in points
                    if float(p.get("score", 0)) < float(p.get("max", 1))
                ]
                return FeynmanResult(
                    score=_score_from_points(points),
                    feedback=data.get("feedback", "已评估"),
                    score_points=points,
                    gap_types=gap_types[:2],
                    probes=probes,
                    evidence_failures=failures,
                )
        except Exception as e:  # noqa: BLE001
            logger.warning("费曼评估失败: %s", e)

    # 无 LLM / 失败：中性评估
    return FeynmanResult(
        score=0.5,
        feedback="未配置 LLM，无法证据化评估讲回去。请到设置配置 provider 后重试。",
        evaluated_by="code",
    )
