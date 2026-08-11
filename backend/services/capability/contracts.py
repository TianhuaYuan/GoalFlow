from __future__ import annotations

from typing import Any, Literal, Protocol

from pydantic import BaseModel, Field


class CapabilitySpec(BaseModel):
    name: str
    version: str = "1"
    allowed_tools: tuple[str, ...] = ()
    timeout_seconds: int = Field(default=60, ge=1, le=900)
    token_budget: int = Field(default=4000, ge=0, le=200000)
    side_effect: Literal["none", "proposal", "external"] = "none"


class CapabilityContext(BaseModel):
    workspace_id: int = 1
    job_id: int | None = None
    correlation_id: str | None = None
    state_snapshot: dict[str, Any] = Field(default_factory=dict)
    evidence_summary: list[dict[str, Any]] = Field(default_factory=list)
    allowed_tools: tuple[str, ...] = ()


class CapabilityResult(BaseModel):
    capability: str
    version: str = "1"
    status: Literal["succeeded", "degraded", "failed"]
    output: dict[str, Any] = Field(default_factory=dict)
    error_code: str | None = None
    error_message: str | None = None
    retryable: bool = False
    evidence: list[dict[str, Any]] = Field(default_factory=list)
    prompt_tokens: int = 0
    completion_tokens: int = 0
    latency_ms: int = 0


class Capability(Protocol):
    spec: CapabilitySpec

    async def execute(self, request: dict[str, Any], context: CapabilityContext) -> CapabilityResult: ...
