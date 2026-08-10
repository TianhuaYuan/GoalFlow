from __future__ import annotations

from dataclasses import dataclass

from models.learning_event import LearningEvidence


@dataclass(frozen=True)
class EvidenceSummary:
    subject: str
    count: int
    latest_score: float | None


def summarize_evidence(items: list[LearningEvidence], subject: str) -> EvidenceSummary:
    selected = [item for item in items if item.subject == subject]
    scores = [item.value for item in selected if item.value is not None]
    return EvidenceSummary(subject, len(selected), scores[0] if scores else None)
