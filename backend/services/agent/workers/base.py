"""BaseWorker — 编排 Worker 抽象基类（Template Method 模式）。

精简自 cr-agent `services/workers/base.py`，按 Cortex 适配：
- 主流程 `run(context)` 是具体方法（build→execute→parse 模板），子类只设
  `role` + `system_prompt` 并实现 `_execute(db, context, events)`
- `__init_subclass__` 类定义时校验 role/system_prompt 非空（漏设立即 TypeError）
- 容错（Partial Failure 不阻塞整条链路）：
  1. `_execute` 超时（asyncio.wait_for，`timeout` 默认 settings.llm_timeout_seconds）→ 降级
  2. `_execute` 抛异常 → 降级（不抛，graph 不被单 worker 阻塞）
  3. `_call_llm` 走 LLMClient（自带 with_retry + CircuitBreaker），流式优先推 token
  4. `_parse_response` 解析失败 → 降级标记
- 会话隔离：每个 `run` 内 `async with self.db_factory() as db`（session-per-node，
  不复用请求 session；state 不放 db/llm_client，只放 JSON 安全数据）
- 进度事件：`_emit` 同时写入 events 列表 + `get_stream_writer`（graph 上下文中推
  到 SSE custom 流；graph 外安全降级 no-op）
"""
import asyncio
import logging
import time
from abc import ABC

from core.config import settings
from services.agent.common import extract_json_array
from services.agent.contracts import ErrorEnvelope, WorkerResult

logger = logging.getLogger(__name__)


class BaseWorker(ABC):
    role: str = ""
    system_prompt: str = ""
    output_schema: dict | None = None  # 可选输出 JSON schema（校验用）
    timeout: float = settings.llm_timeout_seconds

    def __init__(self, llm_client, db_factory):
        # ABC 无 @abstractmethod 时不自动阻止实例化，手动守卫
        if type(self) is BaseWorker:
            raise TypeError("BaseWorker 是抽象基类，不能直接实例化")
        self.llm_client = llm_client
        self.db_factory = db_factory

    def __init_subclass__(cls, **kwargs):
        super().__init_subclass__(**kwargs)
        if not getattr(cls, "role", ""):
            raise TypeError(f"{cls.__name__} 必须定义非空的 role")
        if not getattr(cls, "system_prompt", ""):
            raise TypeError(f"{cls.__name__} 必须定义非空的 system_prompt")

    # ── 主流程（Template Method，子类不重写）────────────────────

    async def run(self, context: dict) -> dict:
        """open session → _execute（带超时）→ 永不抛。

        返回：{"ok", "output", "error", "degraded", "events"}
        - ok=True：正常完成；ok=False：降级（超时/异常），degraded=True
        - events：本次 worker 产生的进度事件（_emit 收集，另已流式推送）
        """
        events: list[dict] = []
        try:
            async with self.db_factory() as db:
                output = await asyncio.wait_for(
                    self._execute(db, context, events), timeout=self.timeout
                )
            return {
                "ok": True,
                "output": output,
                "error": None,
                "degraded": False,
                "events": events,
            }
        except asyncio.TimeoutError:
            logger.warning("Worker[%s] 超时（%ss）", self.role, self.timeout)
            return {
                "ok": False,
                "output": None,
                "error": f"{self.role} Worker 超时（{self.timeout}s）",
                "degraded": True,
                "events": events,
            }
        except Exception as exc:  # noqa: BLE001
            logger.warning("Worker[%s] 执行异常: %s", self.role, exc)
            return {
                "ok": False,
                "output": None,
                "error": f"{self.role} Worker 执行异常: {exc}",
                "degraded": True,
                "events": events,
            }

    async def run_typed(self, context: dict, *, caused_by: str | None = None) -> WorkerResult:
        """Return the canonical result while keeping legacy ``run`` callers stable."""
        started_at = time.perf_counter()
        legacy = await self.run(context)
        latency_ms = round((time.perf_counter() - started_at) * 1000)
        if legacy.get("ok"):
            return WorkerResult.success(
                self.role,
                legacy.get("output"),
                events=legacy.get("events") or [],
                caused_by=caused_by,
                latency_ms=latency_ms,
            )
        return WorkerResult.failure(
            self.role,
            ErrorEnvelope(
                code="worker_degraded",
                message=legacy.get("error") or "worker degraded",
                category="execution",
                retryable=True,
            ),
            events=legacy.get("events") or [],
            caused_by=caused_by,
            latency_ms=latency_ms,
        )
    # ── 子类实现 ──────────────────────────────────────────────

    async def _execute(self, db, context: dict, events: list[dict]) -> dict:
        raise NotImplementedError(f"{self.role} Worker 未实现 _execute")

    # ── 可复用钩子 ────────────────────────────────────────────

    def _emit(self, events: list[dict], message: str, pct: int | None = None) -> None:
        """记录进度事件（进 events + 尝试推 SSE custom 流）。"""
        payload = {
            "type": "worker_progress",
            "role": self.role,
            "message": message,
            "pct": pct,
        }
        events.append(payload)
        try:
            from langgraph.config import get_stream_writer

            get_stream_writer()(payload)
        except (RuntimeError, ImportError):
            pass  # 不在 graph 上下文中，仅本地记录

    async def _call_llm(
        self, events: list[dict], messages: list[dict], temperature: float = 0.3
    ) -> str:
        """调 LLM（LLMClient 自带 with_retry + CircuitBreaker）。

        流式优先：graph 上下文中有 stream_writer 时逐 token 推 SSE custom 流；
        否则回退非流式 chat。
        """
        if self.llm_client is None:
            raise ValueError("LLM 未配置，无法调用")
        writer = None
        try:
            from langgraph.config import get_stream_writer

            writer = get_stream_writer()
        except (RuntimeError, ImportError):
            writer = None

        if writer is not None:
            chunks: list[str] = []
            async for delta, _usage in self.llm_client.stream_chat(
                messages, temperature=temperature
            ):
                if delta:
                    chunks.append(delta)
                    writer({"type": "token", "role": self.role, "content": delta})
            return "".join(chunks)

        content, _usage = await self.llm_client.chat(messages, temperature=temperature)
        return content

    def _parse_response(self, text: str, events: list[dict]) -> dict:
        """解析 LLM JSON 输出 → {"ok", "data" | "error", "degraded"}。

        支持数组（extract_json_array）与单对象；output_schema 非空时做键集校验。
        """
        try:
            data = extract_json_array(text)
        except ValueError as exc:
            events.append(
                {
                    "type": "worker_progress",
                    "role": self.role,
                    "message": f"LLM 输出解析失败: {exc}",
                    "pct": None,
                }
            )
            return {"ok": False, "error": f"解析失败: {exc}", "degraded": True}
        if self.output_schema is not None and data:
            if isinstance(data, list):
                data = data[0]
            if not isinstance(data, dict):
                return {"ok": False, "error": "输出不是对象", "degraded": True}
            missing = set(self.output_schema.keys()) - set(data.keys())
            if missing:
                return {
                    "ok": False,
                    "error": f"输出缺字段: {sorted(missing)}",
                    "degraded": True,
                }
        return {"ok": True, "data": data, "degraded": False}
