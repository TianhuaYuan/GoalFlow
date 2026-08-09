from datetime import datetime

import pytest
from pydantic import ValidationError

from models.agent import AgentEvent
from services.agent.contracts import (
    AgentMessage,
    ErrorEnvelope,
    WorkerResult,
)


def test_worker_result_success_exposes_typed_and_legacy_views():
    result = WorkerResult.success(
        worker="researcher",
        output={"directions": []},
        latency_ms=42,
        caused_by="plan_generate",
    )

    assert result.status == "succeeded"
    assert result.output == {"directions": []}
    assert result["ok"] is True
    assert result["degraded"] is False
    assert result.get("worker") == "researcher"
    assert result.to_legacy()["output"] == {"directions": []}


def test_worker_result_failure_requires_error_envelope():
    with pytest.raises(ValidationError):
        WorkerResult(
            worker="planner",
            status="failed",
            output=None,
            error=None,
            latency_ms=10,
        )

    result = WorkerResult.failure(
        worker="planner",
        error=ErrorEnvelope(code="missing_target", message="target_id required"),
        latency_ms=10,
    )
    assert result["ok"] is False
    assert result["degraded"] is True
    assert result["error"] == "target_id required"


def test_agent_message_has_causal_and_idempotency_contract():
    message = AgentMessage(
        id="msg-1",
        run_id=7,
        message_type="worker.result",
        sender="researcher",
        recipients=["planner"],
        cause_by="plan_generate",
        parent_message_id="msg-0",
        payload={"directions": []},
        idempotency_key="run-7:researcher:1",
    )

    assert message.schema_version == "1"
    assert message.recipients == ["planner"]
    assert message.payload == {"directions": []}


def test_agent_event_persists_causality_version_and_idempotency():
    event = AgentEvent(
        run_id=7,
        event_type="worker_result",
        payload={"worker": "researcher"},
        event_id="evt-1",
        parent_event_id="evt-0",
        cause_by="plan_generate",
        schema_version="1",
        idempotency_key="run-7:researcher:1",
        attempt=1,
    )

    assert event.event_id == "evt-1"
    assert event.parent_event_id == "evt-0"
    assert event.cause_by == "plan_generate"
    assert event.schema_version == "1"
    assert event.idempotency_key == "run-7:researcher:1"
    assert event.attempt == 1
