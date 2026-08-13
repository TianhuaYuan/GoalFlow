"""LLM 输出 JSON 提取工具（统一解析，避免各服务重复实现）。"""

from __future__ import annotations

import json
import re


def extract_json_object(text: str) -> dict:
    """从 LLM 输出中稳健提取 JSON 对象（容忍 markdown 围栏/前后缀）。"""
    text = text.strip()
    fence = re.search(r"```(?:json)?\s*(.*?)```", text, re.DOTALL)
    if fence:
        text = fence.group(1).strip()
    start = text.find("{")
    end = text.rfind("}")
    if start == -1 or end == -1 or end <= start:
        raise ValueError("未找到 JSON 对象")
    return json.loads(text[start : end + 1])


def extract_json_array(text: str) -> list[dict]:
    """从 LLM 输出中稳健提取 JSON 数组（容忍 markdown 围栏/前后缀）。"""
    text = text.strip()
    fence = re.search(r"```(?:json)?\s*(.*?)```", text, re.DOTALL)
    if fence:
        text = fence.group(1).strip()
    start = text.find("[")
    end = text.rfind("]")
    if start == -1 or end == -1 or end <= start:
        raise ValueError("未找到 JSON 数组")
    return json.loads(text[start : end + 1])
