from types import SimpleNamespace

from models.target import LearningTarget
from services.agent import actions
from services.agent.actions import (
    PLANNER_ACTION,
    PlannerAction,
    ResearchAction,
)
from services.agent.roles import RoleSession


def test_role_session_enforces_allowed_actions_and_keeps_working_memory():
    session = RoleSession(
        name="planner",
        goal="Generate a draft learning plan",
        allowed_actions=[PLANNER_ACTION.name],
    )

    assert session.can_execute(PLANNER_ACTION.name)
    assert not session.can_execute("vault.export")

    message = session.remember(
        run_id=3,
        message_type="action.result",
        payload={"plan_id": 9},
        cause_by="plan_generate",
    )
    assert message.sender == "planner"
    assert session.working_memory == [message]


def test_action_spec_generates_stable_parameterized_idempotency_key():
    first = PLANNER_ACTION.idempotency_key(3, {"target_id": 7, "duration_days": 14})
    second = PLANNER_ACTION.idempotency_key(3, {"duration_days": 14, "target_id": 7})

    assert first == second
    assert first == "run:3:action:planner.generate_plan:duration_days=14:target_id=7"


async def test_planner_action_is_typed_and_does_not_store_runtime_dependencies(monkeypatch):
    target = LearningTarget(id=7, title="Python AI", description="目标", status="active")

    class FakeDb:
        async def get(self, model, target_id):
            assert model is LearningTarget
            assert target_id == 7
            return target

    async def fake_generate_plan(db, target, llm_client, *, total_days=None):
        assert db is fake_db
        assert llm_client == "llm"
        assert total_days == 14
        return SimpleNamespace(id=9, title="Python AI 路线", status="draft", description="desc")

    fake_db = FakeDb()
    monkeypatch.setattr(actions, "generate_plan", fake_generate_plan)
    action = PlannerAction()
    result = await action.execute(
        fake_db,
        {"target_id": 7, "duration_days": 14},
        "llm",
    )

    assert result.plan_id == 9
    assert result.status == "draft"
    assert not hasattr(action, "db")
    assert not hasattr(action, "llm_client")


async def test_research_action_returns_typed_output(monkeypatch):
    async def fake_research(topic, llm_client):
        assert topic == "AI agents"
        assert llm_client == "llm"
        return {
            "summary": "summary",
            "directions": [{"name": "fundamentals"}],
            "order_advice": "start here",
            "sources": [],
        }

    monkeypatch.setattr(actions, "research_topic", fake_research)
    result = await ResearchAction().execute(None, {"topic": "AI agents"}, "llm")

    assert result.summary == "summary"
    assert result.directions[0]["name"] == "fundamentals"
