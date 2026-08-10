"""Run-scoped RoleSession inspired by MetaGPT Role, without global state."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field

from services.agent.contracts import AgentMessage
from services.learning.capabilities import CAPABILITY_BY_ROLE


class RoleSession(BaseModel):
    name: str
    goal: str = ""
    allowed_actions: list[str] = Field(default_factory=list)
    working_memory: list[AgentMessage] = Field(default_factory=list)

    def can_execute(self, action_name: str) -> bool:
        return action_name in self.allowed_actions

    @property
    def capability_name(self) -> str:
        return CAPABILITY_BY_ROLE.get(self.name, self.name)

    def remember(
        self,
        *,
        run_id: int,
        message_type: str,
        payload: dict[str, Any],
        cause_by: str | None = None,
        recipients: list[str] | None = None,
    ) -> AgentMessage:
        message = AgentMessage(
            run_id=run_id,
            message_type=message_type,
            sender=self.name,
            recipients=recipients or [],
            cause_by=cause_by,
            payload=payload,
            idempotency_key=f"run:{run_id}:role:{self.name}:memory:{len(self.working_memory) + 1}",
        )
        self.working_memory.append(message)
        return message
