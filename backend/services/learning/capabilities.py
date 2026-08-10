"""Capability-agent contract.

Capabilities may propose work from a read-only snapshot.  They do not receive
SQLAlchemy sessions, provider secrets, or arbitrary database write handles.
The existing LangGraph workers are kept behind this contract as a compatibility
adapter while the product-facing runtime moves to event/policy semantics.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Protocol


@dataclass(frozen=True)
class CapabilityContext:
    request: str
    state_snapshot: dict[str, Any] = field(default_factory=dict)
    evidence_summary: list[dict[str, Any]] = field(default_factory=list)
    budget_tokens: int = 0
    allowed_tools: tuple[str, ...] = ()


@dataclass(frozen=True)
class CapabilityProposal:
    capability: str
    output: dict[str, Any]
    requires_approval: bool = True


class LearningCapability(Protocol):
    name: str

    async def propose(self, context: CapabilityContext) -> CapabilityProposal: ...


CAPABILITY_BY_ROLE = {
    "researcher": "resource_research",
    "planner": "curriculum_proposal",
    "pattern_miner": "evidence_classification",
    "mastery_judge": "assessment_interpretation",
    "meta_coach": "coaching_copy",
    "vault": "export_preparation",
    "stats": "progress_summary",
}


def capability_context_from_request(request: str, context: dict[str, Any] | None = None) -> CapabilityContext:
    source = context or {}
    return CapabilityContext(
        request=request,
        state_snapshot=dict(source.get("state_snapshot") or {}),
        evidence_summary=list(source.get("evidence_summary") or []),
        budget_tokens=int(source.get("budget_tokens") or 0),
        allowed_tools=tuple(source.get("allowed_tools") or ()),
    )


def sanitize_worker_context(intent: str, context: dict[str, Any] | None = None) -> dict[str, Any]:
    """Create the only context shape exposed to a capability adapter."""
    capability_context = capability_context_from_request(intent, context)
    return {
        "request": capability_context.request,
        "state_snapshot": capability_context.state_snapshot,
        "evidence_summary": capability_context.evidence_summary,
        "budget_tokens": capability_context.budget_tokens,
        "allowed_tools": list(capability_context.allowed_tools),
        # Existing capability adapters still need domain request parameters.
        "target_id": (context or {}).get("target_id"),
        "topic": (context or {}).get("topic", ""),
    }
