from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class LearningStateSnapshot:
    topic: str
    mastery: float
    due_reviews: int
    error_streak: int
    confidence: float


def state_from_scores(topic: str, scores: list[float], *, due_reviews: int = 0) -> LearningStateSnapshot:
    mastery = sum(scores[-5:]) / max(1, len(scores[-5:])) if scores else 0.0
    streak = 0
    for score in reversed(scores):
        if score < 0.8:
            streak += 1
        else:
            break
    confidence = min(0.95, 0.5 + len(scores) * 0.1)
    return LearningStateSnapshot(topic, mastery, due_reviews, streak, confidence)
