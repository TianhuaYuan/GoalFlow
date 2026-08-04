"""方向调研 + 资源推荐（M3 缺口，联网搜索语义）。

LLM 基于目标做方向拆解并推荐可溯源学习资源；无 LLM 时模板。
"""

from __future__ import annotations

import json
import logging
import re

from services.llm.client import LLMClient

logger = logging.getLogger(__name__)

_RESEARCH_PROMPT = """你是学习方向规划专家。用户想学「{topic}」，请给出：
1. 这个方向的核心子方向（3-5 个）
2. 每个子方向推荐 2-3 个学习资源（书籍/课程/官方文档/知名博客，尽量给可核实的来源，不要编造不存在的链接；不确定就用名称+平台，如"《某书》· 某出版社"）
3. 学习顺序建议（一句话）
只输出 JSON：
{{"summary": "方向总览一句话", "directions": [{{"name": "子方向", "description": "一句话", "resources": [{{"title": "资源名", "platform": "平台/出版社", "url": ""}}]}}], "order_advice": "学习顺序建议"}}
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


def _template_research(topic: str) -> dict:
    return {
        "summary": f"「{topic}」建议先建立基础概念，再深入核心实践。",
        "directions": [
            {
                "name": f"{topic} 基础",
                "description": "掌握核心概念与上手实践",
                "resources": [
                    {"title": "官方文档", "platform": "官方", "url": ""},
                    {"title": "入门教程", "platform": "社区", "url": ""},
                ],
            },
            {
                "name": f"{topic} 进阶",
                "description": "深入机制与最佳实践",
                "resources": [
                    {"title": "进阶专题", "platform": "社区", "url": ""},
                    {"title": "经典书籍", "platform": "出版社", "url": ""},
                ],
            },
        ],
        "order_advice": "先基础后进阶，边学边做一个小实践。",
    }


async def research_topic(topic: str, llm_client: LLMClient | None = None) -> dict:
    """方向调研：LLM 生成，失败降级模板。"""
    if llm_client is not None:
        try:
            content, _ = await llm_client.chat(
                [
                    {"role": "system", "content": "你是结构化 JSON 输出器，只输出 JSON。"},
                    {"role": "user", "content": _RESEARCH_PROMPT.format(topic=topic)},
                ],
                temperature=0.6,
            )
            data = _extract_json(content)
            if data.get("directions"):
                return data
        except Exception as e:  # noqa: BLE001
            logger.warning("方向调研失败，降级模板: %s", e)

    return _template_research(topic)
