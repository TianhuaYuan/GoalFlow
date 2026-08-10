from services.agent.roles import RoleSession
from services.learning.capabilities import CapabilityContext, capability_context_from_request


def test_roles_are_named_capabilities_and_context_has_no_database_handle():
    role = RoleSession(name="researcher")
    assert role.capability_name == "resource_research"
    context = capability_context_from_request("research", {"db": "must-not-cross-boundary", "topic": "RAG"})
    assert isinstance(context, CapabilityContext)
    assert not hasattr(context, "db")
    assert "db" not in context.state_snapshot
