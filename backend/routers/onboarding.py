"""首次启动引导（/api/onboarding）：配 LLM → 设目标 → 标记完成。

M2 完成前半段（配 LLM + 设目标）；M3 在此基础上生成学习计划。
"""

from __future__ import annotations

import logging
from uuid import uuid4

from fastapi import APIRouter, Depends, Request
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from core.database import get_db
from core.exceptions import NotFoundError
from models.agent import AgentRun
from models.provider import LLMProvider
from models.target import LearningPlan, LearningTarget
from schemas.onboarding import OnboardingComplete
from services.agent.runner import start_run
from services.llm.client import get_llm_client
from services.profile import get_or_create_profile

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/onboarding")


async def _count(db: AsyncSession, model) -> int:
    result = await db.execute(select(func.count()).select_from(model))
    return result.scalar_one()


@router.get("/status")
async def onboarding_status(db: AsyncSession = Depends(get_db)):
    profile = await get_or_create_profile(db)
    provider_count = await _count(db, LLMProvider)
    target_count = await _count(db, LearningTarget)
    return {
        "done": profile.onboarding_done,
        "has_provider": provider_count > 0,
        "has_target": target_count > 0,
    }


@router.get("")
async def get_onboarding(db: AsyncSession = Depends(get_db)):
    profile = await get_or_create_profile(db)
    provider_count = await _count(db, LLMProvider)
    target_count = await _count(db, LearningTarget)
    return {
        "profile": profile.to_dict(),
        "has_provider": provider_count > 0,
        "has_target": target_count > 0,
    }


@router.post("/complete")
async def complete_onboarding(body: OnboardingComplete, request: Request, db: AsyncSession = Depends(get_db)):
    """提交引导：写入画像 → 激活 provider（可选）→ 创建首个目标 → 后台触发 plan_generate。

    计划生成复用多 Agent 编排：run 创建流程精简自 routers/agent.py create_run
    （插 AgentRun → flush 拿 id → 唯一 thread_id → start_run 后台执行）。
    """
    profile = await get_or_create_profile(db)
    profile.goal = body.goal
    if body.nickname:
        profile.nickname = body.nickname
    if body.background:
        profile.background = body.background

    # 激活指定 provider（单选）
    if body.provider_id is not None:
        provider = await db.get(LLMProvider, body.provider_id)
        if provider is None:
            raise NotFoundError("Provider 不存在")
        # 将其他 provider 置为非激活（单选）
        others = (await db.execute(select(LLMProvider).where(LLMProvider.id != provider.id))).scalars()
        for p in others:
            p.is_active = False
        provider.is_active = True

    # 创建首个目标（若还没有目标）
    target_count = await _count(db, LearningTarget)
    created_target_id: int | None = None
    if target_count == 0:
        title = body.title or (body.goal[:28] + ("…" if len(body.goal) > 28 else ""))
        target = LearningTarget(title=title, description=body.goal, is_active=True)
        db.add(target)
        await db.flush()  # 立即取主键 id，供后台计划生成使用
        created_target_id = target.id

    profile.onboarding_done = True
    await db.commit()

    # 后台生成学习计划（复用 Agent 编排，services/agent/runner.py 的 start_run）：
    # 刚创建目标 → 触发；已有目标但无进行中 plan_generate/草稿 → 触发（重跑引导可修复此前失败）。
    run_id: int | None = None
    plan_queued = False
    plan_target_id: int | None = created_target_id
    if plan_target_id is None and target_count > 0:
        in_flight = (
            await db.execute(
                select(AgentRun.id)
                .where(
                    AgentRun.intent == "plan_generate",
                    AgentRun.status.in_(("running", "awaiting_approval")),
                )
                .limit(1)
            )
        ).scalar_one_or_none()
        has_plan = (await db.execute(select(LearningPlan.id).limit(1))).scalar_one_or_none()
        if in_flight is None and has_plan is None:
            plan_target_id = (
                await db.execute(select(LearningTarget.id).order_by(LearningTarget.id).limit(1))
            ).scalar_one_or_none()

    if plan_target_id is not None:
        try:
            llm_client = await get_llm_client(db)
            if llm_client is not None:
                # 完全模仿 routers/agent.py create_run：插 AgentRun → flush 拿 id → 唯一 thread_id → commit → start_run
                run = AgentRun(thread_id="", intent="plan_generate", status="running")
                db.add(run)
                await db.flush()
                run.thread_id = f"run-{run.id}-{uuid4().hex[:8]}"
                await db.commit()
                await db.refresh(run)
                start_run(
                    run.id,
                    run.thread_id,
                    "plan_generate",
                    {"target_id": plan_target_id, "topic": ""},
                    llm_client,
                    getattr(getattr(request.state, "actor", None), "workspace_id", 1),
                )
                run_id = run.id
                plan_queued = True
        except Exception:
            logger.exception("后台计划生成启动失败（不影响引导完成）")
            run_id = None
            plan_queued = False

    status = await onboarding_status(db)
    return {"ok": True, **status, "run_id": run_id, "plan_queued": plan_queued}
