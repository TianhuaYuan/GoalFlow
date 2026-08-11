"""统一 LLM 抽象层（Cherry Studio/NextChat 同款思路）。

所有 provider（DeepSeek/OpenAI/通义/Ollama）都是 OpenAI 兼容端点，
用 AsyncOpenAI 一个 client 覆盖，仅 base_url/api_key/model 不同。
流式/非流式统一返回，网络错误走 with_retry 分类降级。
"""

from __future__ import annotations

import re
from typing import Any, AsyncIterator

from openai import AsyncOpenAI
from openai.types.chat import ChatCompletion
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from core.circuit_breaker import CircuitBreaker
from core.config import settings
from core.retry import RetryBudget, with_retry
from models.provider import LLMProvider

# 移植自 NextChat getModelProvider：`split(/@(?!.*@)/)` 按最后一个 @ 切分
_MODEL_PROVIDER_SPLIT_RE = re.compile(r"@(?!.*@)")


async def get_llm_client(db: AsyncSession) -> LLMClient | None:
    """从 providers 表解析 active provider → 共享 LLMClient。

    替代各 router 重复内联的 active-provider 解析（materials.py/quiz.py 各有同构实现）：
    - 无 active provider → 返回 None（调用方走各自确定性 fallback）
    - timeout 接 settings.llm_timeout_seconds（原内联实现丢失了该配置）

    设计思路同 cr-agent core/llm.py get_chat_client：统一解析入口，worker/router 直接取用。
    """
    result = await db.execute(select(LLMProvider).where(LLMProvider.is_active == True))  # noqa: E712
    provider = result.scalars().first()
    if provider is None:
        return None
    return LLMClient(
        base_url=provider.base_url,
        api_key=provider.api_key,
        model=provider.model,
        timeout=settings.llm_timeout_seconds,
    )


def parse_model_provider(model_with_provider: str) -> tuple[str, str | None]:
    """解析 model@providerId 复合 key（移植自 NextChat app/utils/model.ts getModelProvider）。

    按最后一个 `@` 切分（`split(/@(?!.*@)/)`）：
    - `"gpt-4@OpenAi"` → ("gpt-4", "OpenAi")
    - `"claude-3-5-sonnet@20240620@Google"` → ("claude-3-5-sonnet@20240620", "Google")
    - `"deepseek-v4"`（无 @）→ ("deepseek-v4", None)

    返回 (model, provider_id | None)；provider 部分为空串时按 None 处理。
    """
    parts = _MODEL_PROVIDER_SPLIT_RE.split(model_with_provider, maxsplit=1)
    model = parts[0]
    provider = parts[1] if len(parts) > 1 and parts[1] else None
    return model, provider


class LLMUsage:
    """token 用量（与 openai 的 usage 解耦，方便测试断言）。"""

    def __init__(self, prompt_tokens: int = 0, completion_tokens: int = 0) -> None:
        self.prompt_tokens = prompt_tokens
        self.completion_tokens = completion_tokens

    @classmethod
    def from_usage(cls, usage: Any | None) -> "LLMUsage":
        if usage is None:
            return cls()
        return cls(
            prompt_tokens=getattr(usage, "prompt_tokens", 0) or 0,
            completion_tokens=getattr(usage, "completion_tokens", 0) or 0,
        )

    @property
    def total_tokens(self) -> int:
        return self.prompt_tokens + self.completion_tokens

    def to_dict(self) -> dict:
        return {
            "prompt_tokens": self.prompt_tokens,
            "completion_tokens": self.completion_tokens,
            "total_tokens": self.total_tokens,
        }


class LLMClient:
    """单个 provider 的对话客户端。

    Args:
        base_url: OpenAI 兼容端点（如 https://api.deepseek.com/v1）
        api_key: 用户 BYOK key；Ollama 可传空串
        model: 模型名
        timeout: 单次调用超时（秒）
    """

    def __init__(self, base_url: str, api_key: str, model: str, timeout: float = 60.0) -> None:
        self.model = model
        # Ollama 不需要 key，传空串时用占位避免 openai 库报错
        self.client = AsyncOpenAI(
            base_url=base_url,
            api_key=api_key or "sk-not-required",
            timeout=timeout,
            max_retries=0,  # 重试策略由 with_retry 统一管理
        )
        self.budget = RetryBudget(max_retries=2, base_delay=1.0, timeout=timeout)
        # Per-client accumulator lets long-running Agent runs expose the real
        # provider usage even when several workers share one client.
        self.usage_totals = LLMUsage()
        # 每个 provider 独立熔断器：连续失败 5 次进入 OPEN，30s 后试探
        self.breaker = CircuitBreaker(
            name=f"llm:{model}", failure_threshold=5, recovery_timeout=30.0
        )

    async def _create_stream(self, messages: list[dict], temperature: float) -> Any:
        return await self.client.chat.completions.create(
            model=self.model,
            messages=messages,
            temperature=temperature,
            stream=True,
            stream_options={"include_usage": True},
        )

    async def _complete(self, messages: list[dict], temperature: float) -> ChatCompletion:
        return await self.client.chat.completions.create(
            model=self.model,
            messages=messages,
            temperature=temperature,
        )

    async def stream_chat(
        self, messages: list[dict], temperature: float = 0.7
    ) -> AsyncIterator[tuple[str | None, LLMUsage | None]]:
        """流式对话：yield (delta 文本, None)，结束后 yield (None, usage)。"""
        stream = await with_retry(
            self._create_stream,
            messages,
            temperature=temperature,
            budget=self.budget,
            breaker=self.breaker,
        )
        usage = LLMUsage()
        async for chunk in stream:
            if getattr(chunk, "usage", None) is not None:
                usage = LLMUsage.from_usage(chunk.usage)
            if not chunk.choices:
                continue
            delta = chunk.choices[0].delta.content
            if delta:
                yield delta, None
        self.usage_totals.prompt_tokens += usage.prompt_tokens
        self.usage_totals.completion_tokens += usage.completion_tokens
        yield None, usage

    async def chat(self, messages: list[dict], temperature: float = 0.3) -> tuple[str, LLMUsage]:
        """非流式对话（测试连接/简单调用），返回 (content, usage)。"""
        resp = await with_retry(
            self._complete,
            messages,
            temperature=temperature,
            budget=self.budget,
            breaker=self.breaker,
        )
        content = resp.choices[0].message.content or ""
        usage = LLMUsage.from_usage(resp.usage)
        self.usage_totals.prompt_tokens += usage.prompt_tokens
        self.usage_totals.completion_tokens += usage.completion_tokens
        return content, usage
