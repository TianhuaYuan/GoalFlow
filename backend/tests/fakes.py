"""测试替身：FakeLLM 模拟统一 LLM 抽象层，不依赖真实网络。"""

from __future__ import annotations

from typing import Any, AsyncIterator

from services.llm.client import LLMUsage


class FakeLLMClient:
    """模拟 LLMClient（chat + stream_chat 接口对齐）。"""

    def __init__(self, base_url: str = "", api_key: str = "", model: str = "", timeout: float = 60.0) -> None:
        self.model = model
        self.calls: list[tuple] = []
        self.fail_on_chat: Exception | None = None
        self.fail_on_stream: Exception | None = None

    async def chat(self, messages: list[dict], temperature: float = 0.3) -> tuple[str, LLMUsage]:
        self.calls.append(("chat", messages, temperature))
        if self.fail_on_chat:
            raise self.fail_on_chat
        return "连接成功", LLMUsage(prompt_tokens=10, completion_tokens=5)

    async def stream_chat(
        self, messages: list[dict], temperature: float = 0.7
    ) -> AsyncIterator[tuple[str | None, LLMUsage | None]]:
        self.calls.append(("stream", messages, temperature))
        if self.fail_on_stream:
            raise self.fail_on_stream
        for token in ("你好，", "我是 Cortex。"):
            yield token, None
        yield None, LLMUsage(prompt_tokens=20, completion_tokens=10)
