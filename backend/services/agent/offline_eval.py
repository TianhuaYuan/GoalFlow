"""Deterministic offline evaluation for Agent Judge decisions."""

from __future__ import annotations

from collections.abc import Callable, Iterable
from typing import Any, Literal

from pydantic import BaseModel, Field

from services.agent.quality import (
    evaluate_mri_evidence,
    evaluate_plan_quality,
    evaluate_report_consistency,
    evaluate_research_quality,
)

EvaluatorName = Literal[
    "research_quality",
    "plan_quality",
    "mri_evidence",
    "report_consistency",
]


class JudgeCase(BaseModel):
    case_id: str
    evaluator: EvaluatorName
    state: dict[str, Any] = Field(default_factory=dict)
    expected_decision: str
    min_reasons: int = 0


class JudgeCaseResult(BaseModel):
    case_id: str
    evaluator: EvaluatorName
    expected_decision: str
    actual_decision: str
    reasons: list[str] = Field(default_factory=list)
    passed: bool


_EVALUATORS: dict[EvaluatorName, Callable[[dict], dict]] = {
    "research_quality": evaluate_research_quality,
    "plan_quality": evaluate_plan_quality,
    "mri_evidence": evaluate_mri_evidence,
    "report_consistency": evaluate_report_consistency,
}


def evaluate_cases(cases: Iterable[JudgeCase]) -> dict[str, Any]:
    """Run deterministic Judge cases without network, DB or LLM access."""
    results: list[JudgeCaseResult] = []
    for case in cases:
        decision = _EVALUATORS[case.evaluator](case.state)
        reasons = decision.get("reasons") or []
        actual = decision.get("decision", "unknown")
        results.append(
            JudgeCaseResult(
                case_id=case.case_id,
                evaluator=case.evaluator,
                expected_decision=case.expected_decision,
                actual_decision=actual,
                reasons=reasons,
                passed=actual == case.expected_decision and len(reasons) >= case.min_reasons,
            )
        )
    passed = sum(result.passed for result in results)
    return {
        "total": len(results),
        "passed": passed,
        "failed": len(results) - passed,
        "pass_rate": passed / len(results) if results else 1.0,
        "results": [result.model_dump(mode="json") for result in results],
    }
