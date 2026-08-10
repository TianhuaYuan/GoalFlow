"""学习任务（/api/tasks）：今日任务 / 打卡完成。"""

from __future__ import annotations

from datetime import date, datetime

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from core.database import get_db
from core.exceptions import NotFoundError
from models.target import LearningTask
from schemas.task import TaskUpdate
from services.learning_loop import record_learning_event

router = APIRouter(prefix="/tasks")


@router.get("")
async def list_tasks(
    on_date: date | None = None,
    status: str | None = None,
    plan_id: int | None = None,
    db: AsyncSession = Depends(get_db),
):
    stmt = select(LearningTask)
    if on_date:
        stmt = stmt.where(LearningTask.scheduled_date == on_date)
    if status:
        stmt = stmt.where(LearningTask.status == status)
    if plan_id:
        stmt = stmt.where(LearningTask.plan_id == plan_id)
    stmt = stmt.order_by(LearningTask.scheduled_date, LearningTask.id)

    result = await db.execute(stmt)
    return {"tasks": [t.to_dict() for t in result.scalars()]}


@router.get("/today")
async def today_tasks(db: AsyncSession = Depends(get_db)):
    """今日任务（含昨日未完成的汇总，便于打卡页展示）。"""
    today = date.today()
    result = await db.execute(
        select(LearningTask)
        .where(
            (LearningTask.scheduled_date == today)
            | ((LearningTask.scheduled_date < today) & (LearningTask.status.in_(["todo", "doing"])))
        )
        .order_by(LearningTask.scheduled_date, LearningTask.id)
    )
    tasks = [t.to_dict() for t in result.scalars()]
    overdue = [t for t in tasks if t["scheduled_date"] and t["scheduled_date"] < today.isoformat()]
    return {"tasks": tasks, "overdue_count": len(overdue)}


@router.put("/{task_id}")
async def update_task(task_id: int, body: TaskUpdate, db: AsyncSession = Depends(get_db)):
    task = await db.get(LearningTask, task_id)
    if task is None:
        raise NotFoundError("任务不存在")
    task.status = body.status
    if body.scheduled_date is not None:
        task.scheduled_date = body.scheduled_date
    task.completed_at = datetime.now() if body.status == "done" else None
    if body.status == "done":
        await record_learning_event(
            db,
            event_type="task.completed",
            source="tasks",
            subject=task.title,
            payload={"task_id": task.id, "task_type": task.task_type, "importance": task.importance},
        )
    await db.commit()
    await db.refresh(task)
    return task.to_dict()
