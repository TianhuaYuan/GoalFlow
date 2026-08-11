from __future__ import annotations

from services.evaluation.metrics import evidence_coverage


def score_case(case: dict) -> dict:
    observed = case.get("answer", "")
    coverage = evidence_coverage(case.get("evidence_spans", []), observed)
    return {"case_id": case["id"], "evidence_coverage": coverage, "score": coverage, "followup_relevant": bool(case.get("expected_followup"))}
