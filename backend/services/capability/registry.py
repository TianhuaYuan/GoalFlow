from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any

from services.capability.contracts import Capability, CapabilityContext, CapabilityResult, CapabilitySpec


class FunctionCapability:
    def __init__(self, spec: CapabilitySpec, fn: Callable[[dict[str, Any], CapabilityContext], Awaitable[dict[str, Any]]]):
        self.spec = spec
        self._fn = fn

    async def execute(self, request: dict[str, Any], context: CapabilityContext) -> CapabilityResult:
        output = await self._fn(request, context)
        return CapabilityResult(capability=self.spec.name, version=self.spec.version, status="succeeded", output=output)


class CapabilityRegistry:
    def __init__(self):
        self._items: dict[str, Capability] = {}

    def register(self, capability: Capability) -> None:
        if capability.spec.name in self._items:
            raise ValueError(f"capability already registered: {capability.spec.name}")
        self._items[capability.spec.name] = capability

    def get(self, name: str) -> Capability:
        try:
            return self._items[name]
        except KeyError as exc:
            raise KeyError(f"unknown capability: {name}") from exc

    def list(self) -> list[CapabilitySpec]:
        return [item.spec for item in self._items.values()]


async def _summarize_progress(request: dict[str, Any], context: CapabilityContext) -> dict[str, Any]:
    return {
        "summary": request.get("summary", "暂无进展摘要"),
        "next_action": request.get("next_action", "完成一个可验证的小任务"),
        "workspace_id": context.workspace_id,
    }


async def _generate_followup(request: dict[str, Any], context: CapabilityContext) -> dict[str, Any]:
    subject = request.get("subject", "当前能力")
    evidence = request.get("evidence_summary") or context.evidence_summary
    return {
        "question": f"请说明你在「{subject}」方案中如何验证结果，并指出一个失败或边界情况。",
        "reason": "要求补充可验证证据",
        "evidence_count": len(evidence),
    }


capability_registry = CapabilityRegistry()
capability_registry.register(FunctionCapability(
    CapabilitySpec(name="summarize_progress", side_effect="none"),
    _summarize_progress,
))
capability_registry.register(FunctionCapability(
    CapabilitySpec(name="generate_followup_question", side_effect="proposal"),
    _generate_followup,
))
