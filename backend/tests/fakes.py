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


class ScriptedLLM(FakeLLMClient):
    """按 prompt 子串返回罐头 JSON 的 FakeLLM；未命中返回 default 走服务降级。

    用于 Agent worker 测试：worker 内部服务（MRI 分类/判卷/规划等）按 prompt 关键字
    期望特定 JSON。未命中时返回 "连接成功"（各服务降级路径自动兜底）。
    """

    def __init__(self, script: dict[str, str] | None = None, default: str = "连接成功"):
        super().__init__()
        self.script = script or {}
        self.default = default

    async def chat(self, messages: list[dict], temperature: float = 0.3) -> tuple[str, LLMUsage]:
        self.calls.append(("chat", messages, temperature))
        if self.fail_on_chat:
            raise self.fail_on_chat
        user = messages[-1].get("content", "") if messages else ""
        for key, resp in self.script.items():
            if key in user:
                return resp, LLMUsage(prompt_tokens=50, completion_tokens=30)
        return self.default, LLMUsage(prompt_tokens=10, completion_tokens=5)


class SlowLLM(FakeLLMClient):
    """模拟慢 LLM（用于 worker 超时降级路径测试）。"""

    def __init__(self, delay: float = 10.0):
        super().__init__()
        self.delay = delay

    async def chat(self, messages: list[dict], temperature: float = 0.3) -> tuple[str, LLMUsage]:
        import asyncio

        await asyncio.sleep(self.delay)
        return "连接成功", LLMUsage()
