"""Declarative, constrained workflow contracts."""

from __future__ import annotations

from pydantic import BaseModel, Field, model_validator


class WorkflowSpec(BaseModel):
    name: str
    entrypoint: str
    transitions: dict[str, list[str]] = Field(default_factory=dict)
    max_steps: int = 8
    max_cost: float = 0.2
    max_latency_seconds: float = 180.0

    @model_validator(mode="after")
    def validate_transitions(self) -> "WorkflowSpec":
        nodes = set(self.transitions) | {
            target for targets in self.transitions.values() for target in targets
        }
        if self.entrypoint not in nodes:
            raise ValueError(f"entrypoint not declared: {self.entrypoint}")
        if self.max_steps < 1 or self.max_cost <= 0 or self.max_latency_seconds <= 0:
            raise ValueError("workflow limits must be positive")
        return self

    def can_transition(self, current: str, target: str) -> bool:
        return target in self.transitions.get(current, [])


class SupervisorDecision(BaseModel):
    current: str
    next_node: str
    reason: str


class ConstrainedSupervisor:
    def __init__(self, workflow: WorkflowSpec):
        self.workflow = workflow

    def choose(self, current: str, candidates: list[str], reason: str = "declared transition") -> SupervisorDecision:
        allowed = [candidate for candidate in candidates if self.workflow.can_transition(current, candidate)]
        if not allowed:
            raise ValueError(f"no allowed transition from {current}: {candidates}")
        return SupervisorDecision(current=current, next_node=allowed[0], reason=reason)


WORKFLOW_SPECS: dict[str, WorkflowSpec] = {
    "plan_generate": WorkflowSpec(
        name="plan_generate",
        entrypoint="researcher",
        transitions={
            "researcher": ["planner"],
            "planner": ["aggregate"],
            "aggregate": ["plan_gate"],
            "plan_gate": ["END"],
        },
    ),
    "mri": WorkflowSpec(
        name="mri",
        entrypoint="pattern_miner",
        transitions={"pattern_miner": ["aggregate"], "aggregate": ["END"]},
    ),
    "weekly_report": WorkflowSpec(
        name="weekly_report",
        entrypoint="stats",
        transitions={"stats": ["aggregate"], "aggregate": ["END"]},
    ),
    "obsidian_export": WorkflowSpec(
        name="obsidian_export",
        entrypoint="vault",
        transitions={"vault": ["aggregate"], "aggregate": ["END"]},
    ),
}


def get_workflow_spec(intent: str) -> WorkflowSpec:
    try:
        return WORKFLOW_SPECS[intent]
    except KeyError as exc:
        raise KeyError(f"unknown workflow intent: {intent}") from exc
