"""Validation helpers for persisted Worker replay datasets."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field

from services.agent.contracts import ROLE_OUTPUT_SCHEMAS, WorkerResult


class ReplayCase(BaseModel):
    case_id: str
    worker_result: dict[str, Any]
    expected_status: str = "succeeded"


def validate_replay_case(case: ReplayCase) -> dict[str, Any]:
    result = WorkerResult.model_validate(case.worker_result)
    schema = ROLE_OUTPUT_SCHEMAS.get(result.worker)
    if result.status == "succeeded" and schema is not None:
        schema.model_validate(result.output)
    return {
        "case_id": case.case_id,
        "worker": result.worker,
        "status": result.status,
        "passed": result.status == case.expected_status,
    }


def validate_replay_dataset(cases: list[ReplayCase]) -> dict[str, Any]:
    results = [validate_replay_case(case) for case in cases]
    passed = sum(item["passed"] for item in results)
    return {
        "total": len(results),
        "passed": passed,
        "failed": len(results) - passed,
        "pass_rate": passed / len(results) if results else 1.0,
        "results": results,
    }
