from services.agent.quality import evaluate_research_quality


def test_research_quality_retries_once_then_degrades():
    empty = {"worker_results": [{"worker": "researcher", "output": {}}], "round": 0}
    assert evaluate_research_quality(empty)["decision"] == "retry"

    exhausted = {"worker_results": [{"worker": "researcher", "output": {}}], "round": 1}
    assert evaluate_research_quality(exhausted)["decision"] == "degraded_continue"


def test_research_quality_accepts_structured_output():
    state = {
        "worker_results": [
            {"worker": "researcher", "output": {"summary": "ok", "directions": [{"name": "x"}]}}
        ],
        "round": 0,
    }
    assert evaluate_research_quality(state)["decision"] == "accept"
