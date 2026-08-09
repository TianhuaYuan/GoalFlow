"""Deterministic quality gates for workflow artifacts."""

from __future__ import annotations


def evaluate_research_quality(state: dict) -> dict:
    entries = state.get("worker_results") or []
    researcher = next(
        (entry for entry in reversed(entries) if entry.get("worker") == "researcher"),
        None,
    )
    output = (researcher or {}).get("output") or {}
    directions = output.get("directions") or []
    summary = (output.get("summary") or "").strip()
    valid = bool(directions) and bool(summary)
    attempt = int(state.get("round") or 0)
    if valid:
        decision = "accept"
    elif attempt < 1:
        decision = "retry"
    else:
        decision = "degraded_continue"
    return {
        "decision": decision,
        "reasons": [] if valid else ["research output missing summary or directions"],
        "attempt": attempt + 1,
    }


def evaluate_plan_quality(state: dict) -> dict:
    plan = ((state.get("result") or {}).get("plan") or {})
    required = ("plan_id", "title", "status")
    missing = [field for field in required if not plan.get(field)]
    valid_status = plan.get("status") == "draft"
    reasons = [f"missing plan field: {field}" for field in missing]
    if plan and not valid_status:
        reasons.append("plan must remain draft before human approval")
    accepted = not reasons
    return {
        "evaluator": "plan_judge",
        "decision": "accept" if accepted else "escalate",
        "score": 1.0 if accepted else 0.0,
        "reasons": reasons,
    }


def evaluate_mri_evidence(state: dict) -> dict:
    profiles = ((state.get("result") or {}).get("profiles") or [])
    missing = [
        profile.get("pattern_type", "unknown")
        for profile in profiles
        if not profile.get("evidence")
    ]
    score = 1.0 if not profiles else (len(profiles) - len(missing)) / len(profiles)
    return {
        "evaluator": "evidence_judge",
        "decision": "accept" if not missing else "escalate",
        "score": score,
        "reasons": [f"missing evidence: {pattern}" for pattern in missing],
    }


def evaluate_report_consistency(state: dict) -> dict:
    result = state.get("result") or {}
    stats = result.get("stats") or {}
    blindspots = result.get("blindspots") or []
    reasons: list[str] = []
    accuracy = stats.get("accuracy")
    if accuracy is not None and not 0 <= accuracy <= 1:
        reasons.append("stats.accuracy must be between 0 and 1")
    attempts = stats.get("quiz_attempts", 0) or 0
    correct = stats.get("quiz_correct", 0) or 0
    if correct > attempts:
        reasons.append("quiz_correct cannot exceed quiz_attempts")
    if attempts == 0 and accuracy is not None:
        reasons.append("accuracy must be null when quiz_attempts is zero")
    if blindspots and stats.get("accuracy") == 1:
        reasons.append("perfect accuracy conflicts with open blindspot findings")
    return {
        "evaluator": "report_consistency_judge",
        "decision": "accept" if not reasons else "escalate",
        "score": 1.0 if not reasons else 0.0,
        "reasons": reasons,
    }
