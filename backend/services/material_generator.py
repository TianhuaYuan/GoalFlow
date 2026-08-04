"""资料生成（AI 生成 + 溯源）：LLM 生成结构化资料，失败降级模板。

资料落库 + 向量索引由 routers/materials.py 编排。
"""

from __future__ import annotations

import json
import logging
import re

from services.llm.client import LLMClient

logger = logging.getLogger(__name__)

_GEN_PROMPT = """为知识点「{topic}」写一份结构化的学习资料（给 Python AI 方向的学习者）。
要求：通俗易懂、有实际例子、标注关键概念，最后给出 2-3 个可溯源的学习资源链接。
只输出 JSON，不要解释：
{{"title": "资料标题", "content": "markdown 正文，500-800字", "sources": [{{"title": "资源名", "url": "链接"}}]}}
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


def _template_material(topic: str) -> dict:
    """确定性 fallback 资料（无 LLM 演示用）。"""
    return {
        "title": f"{topic} 学习笔记",
        "content": (
            f"# {topic}\n\n"
            "## 核心概念\n"
            f"- **{topic}** 是学习路径中的关键知识点。\n"
            "## 学习要点\n"
            "- 理解核心定义与适用场景\n"
            "- 通过一个实际例子加深理解\n"
            "- 对比相关概念，明确边界\n"
            "## 实践建议\n"
            "- 写一段最小可运行示例\n"
            "- 用费曼方法讲给别人听\n"
        ),
        "sources": [
            {"title": "官方文档", "url": ""},
            {"title": "社区教程", "url": ""},
        ],
    }


async def generate_material(topic: str, llm_client: LLMClient | None) -> dict:
    """生成资料内容（title/content/sources），LLM 失败降级模板。"""
    if llm_client is not None:
        try:
            content, _ = await llm_client.chat(
                [
                    {"role": "system", "content": "你是结构化 JSON 输出器，只输出 JSON。"},
                    {"role": "user", "content": _GEN_PROMPT.format(topic=topic)},
                ],
                temperature=0.6,
            )
            data = _extract_json(content)
            return {
                "title": str(data.get("title", topic)),
                "content": str(data.get("content", "")),
                "sources": data.get("sources", []),
            }
        except Exception as e:  # noqa: BLE001
            logger.warning("LLM 生成资料失败，降级模板: %s", e)

    return _template_material(topic)
