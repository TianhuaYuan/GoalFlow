"""Typed contracts shared by Agent workers, workflows and event persistence."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Generic, Literal, TypeVar
from uuid import uuid4

from pydantic import BaseModel, Field, model_validator

T = TypeVar("T")
WorkerStatus = Literal["succeeded", "degraded", "failed", "skipped"]


class ErrorEnvelope(BaseModel):
    code: str
    message: str
    category: str = "unknown"
    retryable: bool = False


class TokenUsage(BaseModel):
    prompt_tokens: int = 0
    completion_tokens: int = 0

    @property
    def total_tokens(self) -> int:
        return self.prompt_tokens + self.completion_tokens


class WorkerResult(BaseModel, Generic[T]):
    """Canonical Worker result with a small legacy mapping-compatible view."""

    worker: str
    status: WorkerStatus
    output: T | None = None
    error: ErrorEnvelope | None = None
    events: list[dict[str, Any]] = Field(default_factory=list)
    artifact_ids: list[str] = Field(default_factory=list)
    caused_by: str | None = None
    latency_ms: int = 0
    token_usage: TokenUsage | None = None
    retry_count: int = 0

    @model_validator(mode="after")
    def validate_error_state(self) -> "WorkerResult[T]":
        if self.status in {"degraded", "failed"} and self.error is None:
            raise ValueError("degraded/failed WorkerResult requires error")
        return self

    @classmethod
    def success(
        cls,
        worker: str,
        output: T | None = None,
        *,
        latency_ms: int = 0,
        events: list[dict[str, Any]] | None = None,
        caused_by: str | None = None,
        artifact_ids: list[str] | None = None,
        token_usage: TokenUsage | None = None,
    ) -> "WorkerResult[T]":
        return cls(
            worker=worker,
            status="succeeded",
            output=output,
            latency_ms=latency_ms,
            events=events or [],
            caused_by=caused_by,
            artifact_ids=artifact_ids or [],
            token_usage=token_usage,
        )

    @classmethod
    def failure(
        cls,
        worker: str,
        error: ErrorEnvelope,
        *,
        latency_ms: int = 0,
        events: list[dict[str, Any]] | None = None,
        caused_by: str | None = None,
        retry_count: int = 0,
        status: Literal["degraded", "failed"] = "degraded",
    ) -> "WorkerResult[T]":
        return cls(
            worker=worker,
            status=status,
            error=error,
            latency_ms=latency_ms,
            events=events or [],
            caused_by=caused_by,
            retry_count=retry_count,
        )

    def __getitem__(self, key: str) -> Any:
        if key == "ok":
            return self.status == "succeeded"
        if key == "degraded":
            return self.status in {"degraded", "failed"}
        if key == "error":
            return self.error.message if self.error else None
        if key == "events":
            return self.events
        if key == "worker":
            return self.worker
        return getattr(self, key)

    def get(self, key: str, default: Any = None) -> Any:
        try:
            return self[key]
        except (AttributeError, KeyError):
            return default

    def to_legacy(self) -> dict[str, Any]:
        return {
            "worker": self.worker,
            "ok": self.status == "succeeded",
            "output": self.output,
            "error": self.error.message if self.error else None,
            "degraded": self.status in {"degraded", "failed"},
            "events": self.events,
        }


class AgentMessage(BaseModel):
    id: str = Field(default_factory=lambda: f"msg-{uuid4().hex}")
    run_id: int
    message_type: str
    sender: str
    recipients: list[str] = Field(default_factory=list)
    cause_by: str | None = None
    parent_message_id: str | None = None
    payload: dict[str, Any] = Field(default_factory=dict)
    schema_version: str = "1"
    idempotency_key: str
    created_at: datetime = Field(default_factory=datetime.utcnow)


class PlanDraftOutput(BaseModel):
    plan_id: int
    title: str
    status: str
    description: str = ""


class ResearchOutput(BaseModel):
    summary: str = ""
    directions: list[dict[str, Any]] = Field(default_factory=list)
    order_advice: str = ""
    sources: list[dict[str, Any]] = Field(default_factory=list)


class MriOutput(BaseModel):
    profiles: list[dict[str, Any]] = Field(default_factory=list)
    count: int = 0


class StatsOutput(BaseModel):
    period: str
    quiz_attempts: int = 0
    quiz_correct: int = 0
    accuracy: float | None = None
    materials_total: int = 0
    tasks_done_total: int = 0
    fsrs_cards_total: int = 0


class MetaCoachOutput(BaseModel):
    policy_id: int
    name: str
    version: int
    status: str


class MasteryJudgeOutput(BaseModel):
    scanned: int = 0
    regraded: int = 0
    regrades: list[dict[str, Any]] = Field(default_factory=list)


class VaultExportOutput(BaseModel):
    vault_path: str
    tier: str
    count: int = 0


ROLE_OUTPUT_SCHEMAS: dict[str, type[BaseModel]] = {
    "planner": PlanDraftOutput,
    "researcher": ResearchOutput,
    "pattern_miner": MriOutput,
    "stats": StatsOutput,
    "meta_coach": MetaCoachOutput,
    "mastery_judge": MasteryJudgeOutput,
    "vault": VaultExportOutput,
}
