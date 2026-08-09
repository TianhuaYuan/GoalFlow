import json
from pathlib import Path

from services.agent.workers.registry import INTENT_PLAN


def test_intent_golden_contract_matches_registry():
    fixture = Path(__file__).parents[1] / "evaluations" / "intent_golden.json"
    golden = json.loads(fixture.read_text(encoding="utf-8"))["intents"]

    assert set(golden) == set(INTENT_PLAN)
    assert golden["mri"]["nodes"][-1] == "evidence_judge"
    assert golden["plan_generate"]["nodes"][0] == "worker_researcher"
    assert golden["obsidian_export"]["nodes"] == ["worker_vault", "aggregate"]
