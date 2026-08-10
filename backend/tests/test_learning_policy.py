from services.learning.policy import propose_intervention
from services.learning.state import LearningStateSnapshot


def test_low_confidence_repeated_errors_propose_transfer_probe():
    state = LearningStateSnapshot(topic="asyncio", mastery=0.42, error_streak=3, confidence=0.82, due_reviews=0)
    proposal = propose_intervention(state)
    assert proposal.kind == "transfer_probe"
    assert proposal.requires_user_confirmation is True
