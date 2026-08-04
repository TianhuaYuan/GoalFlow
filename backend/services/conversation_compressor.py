"""对话上下文压缩（借鉴 AnythingLLM/Cline：历史超限自动摘要化）。

历史消息超过阈值时，把最旧的一部分压缩为摘要注入 system，
只保留最近 N 条原文，避免上下文无限膨胀。
无 LLM 时降级为规则截断。
"""

from __future__ import annotations

import logging

from services.llm.client import LLMClient

logger = logging.getLogger(__name__)

COMPRESS_THRESHOLD = 24  # 超过此条数触发压缩
COMPRESS_KEEP = 14       # 压缩后保留的最近消息条数

_SUMMARY_PROMPT = """把下面的对话早期内容压缩成一段学习上下文摘要（50-100字），保留关键知识点、已解决的问题、用户的薄弱点信号。只输出摘要文本。"""


def _cannonball(text: str, keep_ratio: float = 0.4) -> str:
    """AnythingLLM Cannonball 中部截断：保留首尾、删中间，双向往外扩。"""
    if len(text) <= 2000:
        return text
    keep = int(len(text) * keep_ratio)
    return (
        text[: keep // 2]
        + "\n\n--早期对话已截断--\n\n"
        + text[-(keep // 2) :]
    )


async def compress_history(
    messages: list[dict],
    llm_client: LLMClient | None = None,
) -> str | None:
    """压缩历史：返回摘要文本；无需压缩或失败时返回 None。"""
    if len(messages) <= COMPRESS_THRESHOLD:
        return None

    old = messages[:-COMPRESS_KEEP]
    text = "\n".join(f"{m['role']}: {m['content'][:200]}" for m in old)

    if llm_client is not None:
        try:
            content, _ = await llm_client.chat(
                [
                    {"role": "system", "content": "你是对话摘要器，只输出摘要。"},
                    {"role": "user", "content": f"{_SUMMARY_PROMPT}\n\n{text[:3000]}"},
                ],
                temperature=0.2,
            )
            if content.strip():
                return f"[早期对话已压缩] {content.strip()}"
        except Exception as e:  # noqa: BLE001
            logger.warning("对话压缩失败，降级 Cannonball: %s", e)

    # 无 LLM / 失败：Cannonball 保首尾截断（比纯丢弃保留更多信息）
    return "[早期对话已压缩] " + _cannonball(text)
