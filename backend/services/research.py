"""方向调研 + 资源推荐（M3 缺口，联网搜索语义）。

真实联网搜索（DuckDuckGo HTML 公开端点，无需 API key）→ LLM 基于真实来源提炼
方向与可溯源资源；搜索失败/无结果时降级到 LLM 自述路径，无 LLM 时模板。

返回结构固定（兼容旧版）：
{summary, directions: [{name, description, resources: [{title, platform, url}]}],
 order_advice, sources}
sources 为真实搜索来源（[{title, url}]），搜索未启用/失败时为空列表（新增字段，可溯源用）。
"""

from __future__ import annotations

import json
import logging
import re
from html.parser import HTMLParser
from urllib.parse import parse_qs, urlencode, urlparse

import httpx

from services.llm.client import LLMClient

logger = logging.getLogger(__name__)

# DuckDuckGo HTML 公开搜索端点（无需 API key），解析结果锚点（class="result__a"）
_DDG_HTML_URL = "https://html.duckduckgo.com/html/"
_SEARCH_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/126 Safari/537.36"
    )
}
_SEARCH_TIMEOUT = 8.0  # 秒；搜索是增强项，超时快速降级
_SEARCH_MAX_RESULTS = 8
_SEARCH_MAX_QUERIES = 2

_RESEARCH_PROMPT = """你是学习方向规划专家。用户想学「{topic}」，请给出：
1. 这个方向的核心子方向（3-5 个）
2. 每个子方向推荐 2-3 个学习资源（书籍/课程/官方文档/知名博客，尽量给可核实的来源，不要编造不存在的链接；不确定就用名称+平台，如"《某书》· 某出版社"）
3. 学习顺序建议（一句话）
只输出 JSON：
{{"summary": "方向总览一句话", "directions": [{{"name": "子方向", "description": "一句话", "resources": [{{"title": "资源名", "platform": "平台/出版社", "url": ""}}]}}], "order_advice": "学习顺序建议"}}
"""

_RESEARCH_PROMPT_WITH_SOURCES = """你是学习方向规划专家。用户想学「{topic}」。以下是真实联网搜索到的候选来源（标题 + URL，均真实存在）：
{sources}
请基于这些真实来源提炼：
1. 这个方向的核心子方向（3-5 个）
2. 每个子方向推荐 2-3 个资源——优先从上方真实来源中挑选，url 必须用上方真实链接（不要编造 URL）；候选不足时可用常识补充，但 url 留空
3. 学习顺序建议（一句话）
只输出 JSON：
{{"summary": "方向总览一句话", "directions": [{{"name": "子方向", "description": "一句话", "resources": [{{"title": "资源名", "platform": "平台/出版社", "url": "真实URL或空"}}]}}], "order_advice": "学习顺序建议"}}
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


def _clean_ddg_url(href: str) -> str:
    """DuckDuckGo 外链经 /l/?uddg=... 跳转，提取真实目标 URL。"""
    if not href:
        return ""
    if href.startswith("/l/?"):
        uddg = parse_qs(urlparse(href).query).get("uddg", [""])[0]
        if uddg:
            return uddg
    if href.startswith("http://") or href.startswith("https://"):
        return href
    return ""


class _ResultLinkParser(HTMLParser):
    """从 DuckDuckGo HTML 结果页提取 result__a 锚点（标题 + href）。"""

    def __init__(self) -> None:
        super().__init__()
        self._in_link = False
        self._href = ""
        self._buf: list[str] = []
        self.results: list[dict] = []

    def handle_starttag(self, tag: str, attrs) -> None:
        if tag != "a":
            return
        attr_map = dict(attrs)
        cls = attr_map.get("class", "") or ""
        if "result__a" in cls.split():
            self._in_link = True
            self._href = attr_map.get("href", "") or ""
            self._buf = []

    def handle_data(self, data: str) -> None:
        if self._in_link:
            self._buf.append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag == "a" and self._in_link:
            title = re.sub(r"\s+", " ", "".join(self._buf)).strip()
            url = _clean_ddg_url(self._href)
            if title and url:
                self.results.append({"title": title, "url": url})
            self._in_link = False


def _parse_ddg_html(html_text: str) -> list[dict]:
    parser = _ResultLinkParser()
    parser.feed(html_text)
    return parser.results


async def _web_search(query: str, limit: int = _SEARCH_MAX_RESULTS) -> list[dict]:
    """真实联网搜索（DuckDuckGo HTML 公开端点，无需 API key）。

    返回 [{"title": ..., "url": ...}]；网络不可用/搜索失败/无结果时返回 []。
    独立纯函数、只依赖入参，便于测试 monkeypatch mock（避免真实网络）。
    """
    queries = [query]
    if len(query) < 20:  # 短查询补一个"教程"查询提高召回
        queries.append(f"{query} 教程")

    seen: set[str] = set()
    results: list[dict] = []
    try:
        async with httpx.AsyncClient(
            timeout=_SEARCH_TIMEOUT, headers=_SEARCH_HEADERS, follow_redirects=True
        ) as client:
            for q in queries[:_SEARCH_MAX_QUERIES]:
                url = f"{_DDG_HTML_URL}?{urlencode({'q': q})}"
                resp = await client.get(url)
                resp.raise_for_status()
                for item in _parse_ddg_html(resp.text):
                    if item["url"] in seen:
                        continue
                    seen.add(item["url"])
                    results.append(item)
                if len(results) >= limit:
                    break
    except Exception as e:  # noqa: BLE001 —— 搜索是增强项，任何失败都安全降级
        logger.warning("联网搜索失败（降级 LLM 自述路径）: %s", e)
        return []
    return results[:limit]


def _format_sources(sources: list[dict]) -> str:
    lines = []
    for i, s in enumerate(sources, 1):
        lines.append(f"{i}. {s.get('title', '')} | {s.get('url', '')}")
    return "\n".join(lines) or "（无）"


def _sources_template(topic: str, sources: list[dict]) -> dict:
    """搜索成功但 LLM 不可用/失败时：模板方向 + 真实来源 URL 填充（保证可溯源）。"""
    data = _template_research(topic)
    pool = list(sources)
    for direction in data["directions"]:
        for res in direction["resources"]:
            if pool:
                src = pool.pop(0)
                if src.get("url"):
                    res["url"] = src["url"]
                    if src.get("title"):
                        res["title"] = src["title"]
    data["sources"] = sources
    return data


async def _llm_research(topic: str, llm_client: LLMClient | None, prompt: str) -> dict | None:
    """LLM 结构化生成方向调研；无 LLM 或解析失败返回 None（由调用方降级）。"""
    if llm_client is None:
        return None
    try:
        content, _ = await llm_client.chat(
            [
                {"role": "system", "content": "你是结构化 JSON 输出器，只输出 JSON。"},
                {"role": "user", "content": prompt},
            ],
            temperature=0.6,
        )
        data = _extract_json(content)
        if data.get("directions"):
            return data
        return None
    except Exception as e:  # noqa: BLE001
        logger.warning("方向调研 LLM 生成失败: %s", e)
        return None


async def research_topic(topic: str, llm_client: LLMClient | None = None) -> dict:
    """方向调研：真实联网搜索 → LLM 基于真实来源提炼（带溯源）。

    失败安全降级链：搜索失败/无结果 → 原 LLM 自述路径（现有逻辑）→ 模板。
    返回结构兼容旧版（新增 sources 字段，空列表表示未启用真实搜索）。
    """
    sources = await _web_search(topic)
    if sources:
        # 有真实来源：LLM 基于来源提炼；LLM 失败则模板方向 + 真实来源 URL
        prompt = _RESEARCH_PROMPT_WITH_SOURCES.format(topic=topic, sources=_format_sources(sources))
        data = await _llm_research(topic, llm_client, prompt)
        if data is None:
            data = _sources_template(topic, sources)
        data.setdefault("sources", sources)
        return data

    # 搜索不可用/无结果：保留原有 LLM 自述路径
    prompt = _RESEARCH_PROMPT.format(topic=topic)
    data = await _llm_research(topic, llm_client, prompt)
    if data is None:
        data = _template_research(topic)
    data.setdefault("sources", [])
    return data
