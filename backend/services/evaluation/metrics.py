from __future__ import annotations


def mean(values: list[float]) -> float:
    return round(sum(values) / len(values), 4) if values else 0.0


def evidence_coverage(expected: list[str], observed: str) -> float:
    if not expected:
        return 1.0
    text = observed.lower()
    return round(sum(1 for item in expected if item.lower() in text) / len(expected), 4)
