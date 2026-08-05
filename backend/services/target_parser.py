"""自然语言解析目标（M2 缺口）：从一句话提取 title/description/deadline。"""

from __future__ import annotations

import json
import logging
import re

from services.llm.client import LLMClient

logger = logging.getLogger(__name__)

_PARSE_PROMPT = """把用户的自然语言学习目标解析为结构化数据。只输出 JSON：
{{"title": "简短标题（≤20字）", "description": "完整目标描述", "deadline": "YYYY-MM-DD 或空字符串", "acceptance_criteria": "自然语言验收标准：达到什么程度算完成（可量化，如通过 XX 认证 / 掌握 XX 并独立完成 XX）"}}
用户输入：{text}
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


async def parse_target_text(text: str, llm_client: LLMClient | None = None) -> dict:
    """解析目标文本。无 LLM / 失败时直接以文本为标题。"""
    if llm_client is not None:
        try:
            content, _ = await llm_client.chat(
                [
                    {"role": "system", "content": "你是结构化 JSON 输出器，只输出 JSON。"},
                    {"role": "user", "content": _PARSE_PROMPT.format(text=text)},
                ],
                temperature=0.1,
            )
            data = _extract_json(content)
            title = str(data.get("title", "")).strip() or text[:28]
            return {
                "title": title,
                "description": str(data.get("description", "")).strip() or text,
                "deadline": str(data.get("deadline", "")).strip() or None,
                "acceptance_criteria": str(data.get("acceptance_criteria", "")).strip() or None,
            }
        except Exception as e:  # noqa: BLE001
            logger.warning("目标解析失败，回退: %s", e)

    return {"title": text[:28], "description": text, "deadline": None, "acceptance_criteria": None}
