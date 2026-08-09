import pytest

from services.agent.workflow import ConstrainedSupervisor, WorkflowSpec, get_workflow_spec


def test_workflow_spec_rejects_invalid_limits():
    with pytest.raises(ValueError):
        WorkflowSpec(
            name="bad",
            entrypoint="start",
            transitions={"start": ["END"]},
            max_steps=0,
        )


def test_plan_workflow_allows_only_declared_transitions():
    workflow = get_workflow_spec("plan_generate")

    assert workflow.can_transition("researcher", "planner")
    assert not workflow.can_transition("researcher", "plan_gate")
    assert workflow.entrypoint == "researcher"


def test_supervisor_cannot_route_outside_workflow_whitelist():
    supervisor = ConstrainedSupervisor(get_workflow_spec("plan_generate"))

    decision = supervisor.choose("researcher", ["plan_gate", "planner"])
    assert decision.next_node == "planner"

    with pytest.raises(ValueError):
        supervisor.choose("researcher", ["plan_gate"])
