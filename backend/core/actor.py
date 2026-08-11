from __future__ import annotations

from dataclasses import dataclass
from contextvars import ContextVar

from fastapi import HTTPException, Request


@dataclass(frozen=True)
class ActorContext:
    user_id: int
    workspace_id: int
    role: str
    email: str = ""


current_workspace_id: ContextVar[int] = ContextVar("current_workspace_id", default=1)


def set_workspace(workspace_id: int):
    return current_workspace_id.set(workspace_id)


def get_optional_actor(request: Request) -> ActorContext | None:
    return getattr(request.state, "actor", None)


def require_actor(request: Request) -> ActorContext:
    actor = get_optional_actor(request)
    if actor is None:
        raise HTTPException(status_code=401, detail="authentication required")
    return actor
