"""Event log and evidence ledger for the learning-loop runtime."""

from __future__ import annotations

from datetime import datetime
from uuid import uuid4

from sqlalchemy import DateTime, Float, JSON, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from core.database import Base
from core.workspace import WorkspaceScopedMixin


class LearningEvent(WorkspaceScopedMixin, Base):
    __tablename__ = "learning_events"

    id: Mapped[int] = mapped_column(primary_key=True)
    event_id: Mapped[str] = mapped_column(
        String(64), unique=True, index=True, default=lambda: f"learn-{uuid4().hex}"
    )
    event_type: Mapped[str] = mapped_column(String(64), index=True)
    source: Mapped[str] = mapped_column(String(64), index=True)
    subject: Mapped[str] = mapped_column(String(128), default="", index=True)
    aggregate_type: Mapped[str] = mapped_column(String(64), default="learning")
    aggregate_id: Mapped[str] = mapped_column(String(64), default="")
    caused_by: Mapped[str] = mapped_column(String(64), default="user")
    schema_version: Mapped[str] = mapped_column(String(16), default="1")
    correlation_id: Mapped[str | None] = mapped_column(String(96), nullable=True, index=True)
    causation_id: Mapped[str | None] = mapped_column(String(96), nullable=True, index=True)
    idempotency_key: Mapped[str | None] = mapped_column(String(160), unique=True, nullable=True, index=True)
    payload_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    payload: Mapped[dict] = mapped_column(JSON, default=dict)
    state: Mapped[str] = mapped_column(String(16), default="recorded", index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


class LearningEvidence(WorkspaceScopedMixin, Base):
    __tablename__ = "learning_evidence"

    id: Mapped[int] = mapped_column(primary_key=True)
    event_id: Mapped[str] = mapped_column(String(64), index=True)
    subject: Mapped[str] = mapped_column(String(128), index=True)
    evidence_type: Mapped[str] = mapped_column(String(32), index=True)
    kind: Mapped[str] = mapped_column(String(32), default="observation", index=True)
    value: Mapped[float | None] = mapped_column(Float, nullable=True)
    summary: Mapped[str] = mapped_column(Text, default="")
    provenance: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
