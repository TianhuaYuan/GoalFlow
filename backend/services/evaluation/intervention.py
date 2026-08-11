from __future__ import annotations

from services.learning.policy import propose_intervention
from services.learning.state import state_from_scores


def evaluate_case(case: dict) -> dict:
    state = state_from_scores(case["subject"], case["scores"])
    decision = propose_intervention(state)
    return {"case_id": case["id"], "expected": case["expected"], "actual": decision.kind, "correct": decision.kind == case["expected"]}
