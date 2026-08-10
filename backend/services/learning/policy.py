from __future__ import annotations

from dataclasses import dataclass

from services.learning.state import LearningStateSnapshot


@dataclass(frozen=True)
class InterventionDecision:
    kind: str
    requires_user_confirmation: bool
    rationale: str


def propose_intervention(state: LearningStateSnapshot) -> InterventionDecision:
    if state.error_streak >= 3 and state.confidence >= 0.75:
        return InterventionDecision("transfer_probe", True, "repeated_error")
    if state.due_reviews > 0:
        return InterventionDecision("review", False, "due_review")
    return InterventionDecision("practice", False, "next_step")
