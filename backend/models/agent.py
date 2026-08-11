"""多 Agent 运行记录：LangGraph checkpoint 可续跑 + SSE 事件回放。"""

from __future__ import annotations

from datetime import datetime
from uuid import uuid4

from sqlalchemy import DateTime, ForeignKey, Integer, JSON, String, Text, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from core.database import Base
from core.workspace import WorkspaceScopedMixin


class AgentRun(WorkspaceScopedMixin, Base):
    __tablename__ = "agent_runs"

    id: Mapped[int] = mapped_column(primary_key=True)
    thread_id: Mapped[str] = mapped_column(String(64), index=True)  # LangGraph thread_id
    intent: Mapped[str] = mapped_column(String(64))  # onboarding/mri/report/plan/...
    status: Mapped[str] = mapped_column(String(16), default="running")  # running/done/failed/cancelled
    state_snapshot: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    owner_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    lease_until: Mapped[datetime | None] = mapped_column(DateTime, nullable=True, index=True)
    heartbeat_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    attempt: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), onupdate=func.now()
    )


class AgentEvent(WorkspaceScopedMixin, Base):
    __tablename__ = "agent_events"

    id: Mapped[int] = mapped_column(primary_key=True)
    run_id: Mapped[int] = mapped_column(ForeignKey("agent_runs.id"), index=True)
    event_type: Mapped[str] = mapped_column(String(32))  # node_start/node_end/error/progress
    payload: Mapped[dict] = mapped_column(JSON, default=dict)
    event_id: Mapped[str] = mapped_column(
        String(64), unique=True, index=True, default=lambda: f"evt-{uuid4().hex}"
    )
    parent_event_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    cause_by: Mapped[str | None] = mapped_column(String(128), nullable=True, index=True)
    schema_version: Mapped[str] = mapped_column(String(16), default="1")
    idempotency_key: Mapped[str | None] = mapped_column(String(128), nullable=True, index=True)
    attempt: Mapped[int] = mapped_column(Integer, default=1)
    latency_ms: Mapped[int] = mapped_column(Integer, default=0)
    prompt_tokens: Mapped[int] = mapped_column(Integer, default=0)
    completion_tokens: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


class AgentActionExecution(WorkspaceScopedMixin, Base):
    __tablename__ = "agent_action_executions"
    __table_args__ = (UniqueConstraint("idempotency_key", name="uq_agent_action_idempotency_key"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    run_id: Mapped[int] = mapped_column(ForeignKey("agent_runs.id"), index=True)
    action_name: Mapped[str] = mapped_column(String(64), index=True)
    idempotency_key: Mapped[str] = mapped_column(String(160), unique=True, index=True)
    status: Mapped[str] = mapped_column(String(16), default="running")
    result: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), onupdate=func.now()
    )
