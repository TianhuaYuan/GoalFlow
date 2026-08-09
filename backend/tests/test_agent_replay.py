import json
from pathlib import Path

from services.agent.replay import ReplayCase, validate_replay_dataset


def test_worker_replay_dataset_validates_against_output_schemas():
    dataset = Path(__file__).parents[1] / "evaluations" / "worker_replay_cases.json"
    cases = [ReplayCase.model_validate(item) for item in json.loads(dataset.read_text(encoding="utf-8"))]

    report = validate_replay_dataset(cases)

    assert report["total"] == 3
    assert report["failed"] == 0
    assert report["pass_rate"] == 1.0
