"""目标管理（/api/targets）：多目标切换/暂停/归档 + 进度快照/目标校准。"""

from __future__ import annotations

from datetime import date, timedelta

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from core.database import get_db
from core.exceptions import AppError, NotFoundError
from models.skill import SkillTopic
from models.target import LearningPlan, LearningTarget, LearningTask, PlanStage
from schemas.target import CalibrationApply, TargetCreate, TargetUpdate

router = APIRouter(prefix="/targets")


async def _deactivate_others(db: AsyncSession, keep_id: int) -> None:
    result = await db.execute(select(LearningTarget).where(LearningTarget.id != keep_id))
    for t in result.scalars():
        t.is_active = False


def _days_left(deadline: date | None) -> int | None:
    if deadline is None:
        return None
    return (deadline - date.today()).days


async def _build_progress(db: AsyncSession, target: LearningTarget) -> dict:
    """目标进度快照（/targets/{id}/progress 与 calibrate 共用）。

    按目标全部学习计划聚合：任务完成数、阶段完成数、技能平均掌握度、剩余天数。
    确定性聚合，遵循 CLAUDE.md「确定性内核 + LLM 外壳」：进度数据一律代码计算。
    """
    plan_ids = list(
        (await db.execute(select(LearningPlan.id).where(LearningPlan.target_id == target.id))).scalars()
    )
    if not plan_ids:
        return {
            "done_tasks": 0,
            "total_tasks": 0,
            "stages_done": 0,
            "total_stages": 0,
            "avg_mastery": None,
            "days_left": _days_left(target.deadline),
        }
    total_tasks = (
        await db.execute(
            select(func.count()).select_from(LearningTask).where(LearningTask.plan_id.in_(plan_ids))
        )
    ).scalar_one()
    done_tasks = (
        await db.execute(
            select(func.count())
            .select_from(LearningTask)
            .where(LearningTask.plan_id.in_(plan_ids), LearningTask.status == "done")
        )
    ).scalar_one()
    total_stages = (
        await db.execute(
            select(func.count()).select_from(PlanStage).where(PlanStage.plan_id.in_(plan_ids))
        )
    ).scalar_one()
    stages_done = (
        await db.execute(
            select(func.count())
            .select_from(PlanStage)
            .where(PlanStage.plan_id.in_(plan_ids), PlanStage.status == "done")
        )
    ).scalar_one()
    avg_mastery = (
        await db.execute(
            select(func.avg(SkillTopic.current_mastery)).where(SkillTopic.plan_id.in_(plan_ids))
        )
    ).scalar_one()
    return {
        "done_tasks": done_tasks,
        "total_tasks": total_tasks,
        "stages_done": stages_done,
        "total_stages": total_stages,
        "avg_mastery": round(float(avg_mastery), 2) if avg_mastery is not None else None,
        "days_left": _days_left(target.deadline),
    }


# 目标校准阈值（确定性逻辑，见 CLAUDE.md 确定性内核）。
_LOW_PCT = 0.4  # 任务/阶段完成率低于该值 = 低进度
_HIGH_PCT = 0.8  # 高于该值 = 高进度
_TIGHT_DAYS = 21  # 剩余不足 3 周 = 时间紧
_EXTEND_DAYS = 14  # 低进度+时间紧：期限顺延天数
_ADVANCE_DAYS = 7  # 高进度：期限提前天数
_SET_DEADLINE_DAYS = 30  # 无期限低进度：建议设定 30 天截止


def _calibrate_recommendations(target: LearningTarget, progress: dict) -> list[dict]:
    """确定性目标校准：按进度快照产出建议 [{field, current, suggested, reason}]。

    规则：低进度+时间紧 → 延后期限/精简验收标准；正常 → 维持；高进度 → 提前/加严验收标准。
    suggested 为可直接应用的值（apply-calibration 写入），维持类建议 field=status 仅供展示。
    """
    total = progress["total_tasks"] or progress["total_stages"] or 0
    if total == 0:
        return [
            {
                "field": "title",
                "current": target.title,
                "suggested": target.title,
                "reason": "暂无学习计划/任务数据，先为目标生成学习路线后再校准",
            }
        ]
    if progress["total_tasks"]:
        pct = progress["done_tasks"] / progress["total_tasks"]
    else:
        pct = progress["stages_done"] / progress["total_stages"]

    days_left = progress["days_left"]
    criteria = (target.acceptance_criteria or "").strip()
    recs: list[dict] = []

    if pct < _LOW_PCT:
        if days_left is not None and days_left < _TIGHT_DAYS:
            recs.append(
                {
                    "field": "deadline",
                    "current": target.deadline.isoformat(),
                    "suggested": (target.deadline + timedelta(days=_EXTEND_DAYS)).isoformat(),
                    "reason": f"进度仅 {pct:.0%}，剩余 {days_left} 天偏紧，建议期限顺延 {_EXTEND_DAYS} 天",
                }
            )
            if criteria:
                recs.append(
                    {
                        "field": "acceptance_criteria",
                        "current": criteria,
                        "suggested": criteria + "\n·（校准精简）非核心验收项降级为完成度自评，聚焦核心可交付物",
                        "reason": f"时间不足，建议精简验收标准（进度 {pct:.0%}）",
                    }
                )
        elif days_left is None:
            recs.append(
                {
                    "field": "deadline",
                    "current": None,
                    "suggested": (date.today() + timedelta(days=_SET_DEADLINE_DAYS)).isoformat(),
                    "reason": f"进度仅 {pct:.0%} 且目标无期限，建议设定 {_SET_DEADLINE_DAYS} 天截止以约束节奏",
                }
            )
        else:
            recs.append(
                {
                    "field": "status",
                    "current": target.status,
                    "suggested": target.status,
                    "reason": f"进度 {pct:.0%} 低于 {_LOW_PCT:.0%}，但剩余 {days_left} 天尚可，建议加密每日任务而非改目标",
                }
            )
    elif pct > _HIGH_PCT:
        if days_left is not None and days_left > _ADVANCE_DAYS:
            recs.append(
                {
                    "field": "deadline",
                    "current": target.deadline.isoformat(),
                    "suggested": (target.deadline - timedelta(days=_ADVANCE_DAYS)).isoformat(),
                    "reason": f"进度 {pct:.0%} 高于预期，可提前 {_ADVANCE_DAYS} 天达成",
                }
            )
        recs.append(
            {
                "field": "acceptance_criteria",
                "current": criteria or "（未设置）",
                "suggested": (
                    criteria + "\n·（校准加严）补充：完成可演示的最终产出并输出复盘"
                    if criteria
                    else "·（校准加严）完成可演示的最终产出，并输出学习复盘"
                ),
                "reason": f"进度 {pct:.0%} 超出预期，建议加严验收标准、扩展挑战",
            }
        )
    else:
        recs.append(
            {
                "field": "status",
                "current": target.status,
                "suggested": target.status,
                "reason": f"进度 {pct:.0%} 处于正常区间，按当前节奏维持即可",
            }
        )
    return recs


@router.get("")
async def list_targets(db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(LearningTarget).order_by(LearningTarget.created_at))
    targets = list(result.scalars())

    # 聚合每个目标的平均掌握度（SkillTopic.plan_id → LearningPlan.target_id）
    plan_target: dict[int, int] = {
        pid: tid
        for pid, tid in (await db.execute(select(LearningPlan.id, LearningPlan.target_id))).all()
    }
    mastery_by_plan: dict[int, float] = {}
    if plan_target:
        rows = (
            await db.execute(
                select(SkillTopic.plan_id, func.avg(SkillTopic.current_mastery))
                .where(SkillTopic.plan_id.in_(plan_target.keys()))
                .group_by(SkillTopic.plan_id)
            )
        ).all()
        mastery_by_plan = {pid: round(float(avg), 3) for pid, avg in rows}

    # 同一目标下多计划取平均
    target_plans: dict[int, list[float]] = {}
    for plan_id, mastery in mastery_by_plan.items():
        tid = plan_target.get(plan_id)
        if tid is not None:
            target_plans.setdefault(tid, []).append(mastery)
    target_mastery: dict[int, float] = {
        tid: round(sum(v) / len(v), 3) for tid, v in target_plans.items() if v
    }

    items = []
    for t in targets:
        d = t.to_dict()
        d["avg_mastery"] = target_mastery.get(t.id)
        items.append(d)
    return {"targets": items}


@router.get("/active")
async def get_active(db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(LearningTarget).where(LearningTarget.is_active == True))  # noqa: E712
    target = result.scalars().first()
    return {"target": target.to_dict() if target else None}


@router.post("")
async def create_target(body: TargetCreate, db: AsyncSession = Depends(get_db)):
    if body.is_active:
        await _deactivate_others(db, keep_id=-1)
    target = LearningTarget(
        title=body.title,
        description=body.description,
        deadline=body.deadline,
        acceptance_criteria=body.acceptance_criteria,
        is_active=body.is_active,
    )
    db.add(target)
    await db.commit()
    await db.refresh(target)
    return target.to_dict()


@router.put("/{target_id}")
async def update_target(target_id: int, body: TargetUpdate, db: AsyncSession = Depends(get_db)):
    target = await db.get(LearningTarget, target_id)
    if target is None:
        raise NotFoundError("目标不存在")
    if body.is_active:
        await _deactivate_others(db, keep_id=target_id)
    updates = body.model_dump(exclude_unset=True)
    for key, value in updates.items():
        setattr(target, key, value)
    await db.commit()
    await db.refresh(target)
    return target.to_dict()


@router.delete("/{target_id}")
async def delete_target(target_id: int, db: AsyncSession = Depends(get_db)):
    target = await db.get(LearningTarget, target_id)
    if target is None:
        raise NotFoundError("目标不存在")
    await db.delete(target)
    await db.commit()
    return {"ok": True}


@router.get("/{target_id}/progress")
async def target_progress(target_id: int, db: AsyncSession = Depends(get_db)):
    """目标进度快照：任务/阶段完成数、平均掌握度、剩余天数（校准的数据基础）。"""
    target = await db.get(LearningTarget, target_id)
    if target is None:
        raise NotFoundError("目标不存在")
    return await _build_progress(db, target)


@router.post("/{target_id}/calibrate")
async def calibrate_target(target_id: int, db: AsyncSession = Depends(get_db)):
    """目标校准：基于进度快照产出建议（延后/维持/提前 + 精简/加严验收标准）。"""
    target = await db.get(LearningTarget, target_id)
    if target is None:
        raise NotFoundError("目标不存在")
    progress = await _build_progress(db, target)
    return {"recommendations": _calibrate_recommendations(target, progress), "progress": progress}


@router.post("/{target_id}/apply-calibration")
async def apply_calibration(target_id: int, body: CalibrationApply, db: AsyncSession = Depends(get_db)):
    """应用一条校准建议：更新 deadline / acceptance_criteria / title。"""
    target = await db.get(LearningTarget, target_id)
    if target is None:
        raise NotFoundError("目标不存在")
    value = (body.value or "").strip()
    if body.field == "deadline":
        if value:
            try:
                target.deadline = date.fromisoformat(value)
            except ValueError:
                raise AppError(f"非法日期: {value}", status_code=400, error_code="invalid_field") from None
        else:
            target.deadline = None
    elif body.field == "acceptance_criteria":
        target.acceptance_criteria = value or None
    elif body.field == "title":
        if not value:
            raise AppError("标题不能为空", status_code=400, error_code="invalid_field")
        target.title = value
    else:
        raise AppError(f"不支持的校准字段: {body.field}", status_code=400, error_code="invalid_field")
    await db.commit()
    await db.refresh(target)
    return target.to_dict()
