from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field


EVENT_TYPES = {
    "quiz.completed",
    "review.rated",
    "feynman.evaluated",
    "material.imported",
    "task.completed",
    "focus.recorded",
    "intervention.confirmed",
}


class LearningEventCreate(BaseModel):
    event_type: str
    aggregate_type: str = "learning"
    aggregate_id: str = ""
    subject: str = ""
    payload: dict[str, Any] = Field(default_factory=dict)
    caused_by: str = "user"


class InterventionDecisionRequest(BaseModel):
    approved: bool
    action: Literal["approved", "rejected", "deferred", "undone"] | None = None
    reason: str = ""


class LearningEventView(BaseModel):
    id: int
    event_id: str
    event_type: str
    aggregate_type: str
    aggregate_id: str
    payload: dict[str, Any]
    caused_by: str
    created_at: str | None
