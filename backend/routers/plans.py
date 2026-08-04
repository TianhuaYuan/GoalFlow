"""学习计划（/api/plans）：方向 → 路线生成 → 阶段 → 任务。"""

from __future__ import annotations

import logging

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from core.database import get_db
from core.exceptions import NotFoundError
from models.provider import LLMProvider
from models.target import LearningPlan, LearningTarget
from schemas.plan import PlanGenerate
from services.llm.client import LLMClient
from services.plan_generator import generate_plan, get_plan_tree, plan_diff
from services.research import research_topic

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/plans")


@router.get("")
async def list_plans(db: AsyncSession = Depends(get_db)):
    result = await db.execute(
        select(LearningPlan, LearningTarget)
        .join(LearningTarget, LearningPlan.target_id == LearningTarget.id)
        .order_by(LearningPlan.created_at.desc())
    )
    return {
        "plans": [
            {
                "id": plan.id,
                "target_id": plan.target_id,
                "target_title": target.title,
                "title": plan.title,
                "description": plan.description,
                "status": plan.status,
                "created_at": plan.created_at.isoformat() if plan.created_at else None,
            }
            for plan, target in result.all()
        ]
    }


@router.get("/{plan_id}")
async def get_plan(plan_id: int, db: AsyncSession = Depends(get_db)):
    return await get_plan_tree(db, plan_id)


@router.post("/research")
async def research(body: PlanGenerate, db: AsyncSession = Depends(get_db)):
    """方向调研 + 资源推荐（联网搜索语义）：为目标方向产出子方向与资源清单。"""
    target = await db.get(LearningTarget, body.target_id)
    if target is None:
        raise NotFoundError("目标不存在")

    llm_client: LLMClient | None = None
    provider_result = await db.execute(select(LLMProvider).where(LLMProvider.is_active == True))  # noqa: E712
    provider = provider_result.scalars().first()
    if provider is not None:
        llm_client = LLMClient(base_url=provider.base_url, api_key=provider.api_key, model=provider.model)

    data = await research_topic(target.title, llm_client)
    return {"research": data, "used_llm": llm_client is not None, "used_web": bool(data.get("sources"))}


@router.post("/generate")
async def create_plan(body: PlanGenerate, db: AsyncSession = Depends(get_db)):
    """为目标生成学习路线（有 active provider 用 LLM，否则模板）。"""
    target = await db.get(LearningTarget, body.target_id)
    if target is None:
        raise NotFoundError("目标不存在")

    # 优先用 active provider 的 LLM
    llm_client: LLMClient | None = None
    provider_result = await db.execute(select(LLMProvider).where(LLMProvider.is_active == True))  # noqa: E712
    provider = provider_result.scalars().first()
    if provider is not None:
        llm_client = LLMClient(
            base_url=provider.base_url,
            api_key=provider.api_key,
            model=provider.model,
        )

    plan = await generate_plan(db, target, llm_client)
    tree = await get_plan_tree(db, plan.id)
    return {"plan": tree, "used_llm": llm_client is not None}


@router.post("/{plan_id}/approve")
async def approve_plan(plan_id: int, db: AsyncSession = Depends(get_db)):
    """人类在环审批：路线/周计划/任务三门控之一，审批后计划生效。

    审批时对比当前 draft 计划与同一目标上一版计划，返回三处门控维度的变更 diff；
    保持原 draft→active 语义兼容（不重构审批状态机）。
    """
    plan = await db.get(LearningPlan, plan_id)
    if plan is None:
        raise NotFoundError("计划不存在")

    diff = await plan_diff(db, plan)
    plan.status = "active"
    await db.commit()
    await db.refresh(plan)
    logger.info("计划 %s 审批通过（draft→active），diff 摘要: %s", plan.id, diff["summary"])
    return {"ok": True, "id": plan.id, "status": plan.status, "diff": diff}


@router.delete("/{plan_id}")
async def delete_plan(plan_id: int, db: AsyncSession = Depends(get_db)):
    plan = await db.get(LearningPlan, plan_id)
    if plan is None:
        raise NotFoundError("计划不存在")
    await db.delete(plan)
    await db.commit()
    return {"ok": True}
