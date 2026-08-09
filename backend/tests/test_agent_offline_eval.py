import json
from pathlib import Path

from services.agent.offline_eval import JudgeCase, evaluate_cases


def test_builtin_judge_dataset_is_reproducible():
    dataset = Path(__file__).parents[1] / "evaluations" / "judge_cases.json"
    cases = [JudgeCase.model_validate(item) for item in json.loads(dataset.read_text(encoding="utf-8"))]

    report = evaluate_cases(cases)

    assert report["total"] == 5
    assert report["failed"] == 0
    assert report["pass_rate"] == 1.0
