"""Declarative Action contracts and stateless capabilities.

Action receives runtime dependencies at call time. It never stores a DB session
or an LLM client, so the same capability can be reused by a Worker or tested
without constructing a LangGraph runtime.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Callable
from typing import Any

from pydantic import BaseModel

from models.target import LearningTarget
from services.agent.contracts import PlanDraftOutput, ResearchOutput
from services.plan_generator import generate_plan
from services.research import research_topic


class ActionSpec(BaseModel):
    name: str
    description: str = ""
    side_effect: bool = False

    def idempotency_key(self, run_id: int, parameters: dict[str, Any] | None = None) -> str:
        params = parameters or {}
        suffix = ":".join(f"{key}={params[key]}" for key in sorted(params))
        return f"run:{run_id}:action:{self.name}" + (f":{suffix}" if suffix else "")


EmitProgress = Callable[[str, int | None], None]


class Action(ABC):
    """A stateless, typed capability invoked by a Worker."""

    spec: ActionSpec

    @abstractmethod
    async def execute(
        self,
        db,
        context: dict[str, Any],
        llm_client,
        *,
        emit: EmitProgress | None = None,
    ):
        raise NotImplementedError


PLANNER_ACTION = ActionSpec(
    name="planner.generate_plan",
    description="Generate a draft learning plan for a target.",
    side_effect=True,
)

VAULT_EXPORT_ACTION = ActionSpec(
    name="vault.export",
    description="Export the current learning knowledge base to Obsidian.",
    side_effect=True,
)

RESEARCH_ACTION = ActionSpec(
    name="researcher.research_topic",
    description="Research a learning direction and return structured sources.",
    side_effect=False,
)


class PlannerAction(Action):
    spec = PLANNER_ACTION

    async def execute(
        self,
        db,
        context: dict[str, Any],
        llm_client,
        *,
        emit: EmitProgress | None = None,
    ) -> PlanDraftOutput:
        target_id = context.get("target_id")
        if not target_id:
            raise ValueError("缺少 context.target_id")
        target = await db.get(LearningTarget, target_id)
        if target is None:
            raise ValueError(f"目标 {target_id} 不存在")

        if emit:
            emit(f"为目标「{target.title}」生成计划草稿", 20)
        plan = await generate_plan(
            db,
            target,
            llm_client,
            total_days=context.get("duration_days"),
        )
        if emit:
            emit(f"计划草稿生成（#{plan.id}，status=draft）", 100)
        return PlanDraftOutput(
            plan_id=plan.id,
            title=plan.title,
            status=plan.status,
            description=plan.description or "",
        )


class ResearchAction(Action):
    spec = RESEARCH_ACTION

    async def execute(
        self,
        db,
        context: dict[str, Any],
        llm_client,
        *,
        emit: EmitProgress | None = None,
    ) -> ResearchOutput:
        topic = (context.get("topic") or "").strip()
        if not topic:
            target_id = context.get("target_id")
            if target_id:
                target = await db.get(LearningTarget, target_id)
                if target is not None:
                    topic = target.title or target.description
        if not topic:
            topic = "Python AI Agent 应用开发"
            if emit:
                emit(f"无 topic，用默认方向「{topic}」", 10)

        if emit:
            emit(f"调研方向：{topic}", 15)
        data = await research_topic(topic, llm_client)
        result = ResearchOutput.model_validate(data)
        if emit:
            emit(f"调研完成，{len(result.directions)} 个方向", 100)
        return result


PLANNER_ACTION_IMPL = PlannerAction()
RESEARCH_ACTION_IMPL = ResearchAction()
