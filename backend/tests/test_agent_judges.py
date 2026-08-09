from services.agent.quality import (
    evaluate_mri_evidence,
    evaluate_plan_quality,
    evaluate_report_consistency,
)


def test_plan_judge_accepts_draft_with_required_fields():
    decision = evaluate_plan_quality({"result": {"plan": {"plan_id": 1, "title": "x", "status": "draft"}}})
    assert decision["decision"] == "accept"
    assert decision["score"] == 1.0


def test_evidence_judge_escalates_profile_without_evidence():
    decision = evaluate_mri_evidence(
        {"result": {"profiles": [{"pattern_type": "boundary", "evidence": []}]}}
    )
    assert decision["decision"] == "escalate"
    assert decision["reasons"]


def test_report_judge_detects_impossible_counts():
    decision = evaluate_report_consistency(
        {"result": {"stats": {"quiz_attempts": 1, "quiz_correct": 2, "accuracy": 2}}}
    )
    assert decision["decision"] == "escalate"
    assert len(decision["reasons"]) == 2
