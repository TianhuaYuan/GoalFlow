"""学习任务（/api/tasks）：今日任务 / 打卡完成。"""

from __future__ import annotations

from datetime import date, datetime

from fastapi import APIRouter, Depends, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from core.database import get_db
from core.exceptions import AppError, NotFoundError
from models.target import LearningTask
from models.task_action import TaskAction
from schemas.task import TaskActionRequest, TaskUpdate
from services.learning_loop import record_learning_event

router = APIRouter(prefix="/tasks")


@router.get("")
async def list_tasks(
    request: Request,
    on_date: date | None = None,
    status: str | None = None,
    plan_id: int | None = None,
    db: AsyncSession = Depends(get_db),
):
    actor = getattr(getattr(request, "state", None), "actor", None)
    workspace_id = actor.workspace_id if actor else 1
    stmt = select(LearningTask).where(LearningTask.workspace_id == workspace_id)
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
async def today_tasks(request: Request, db: AsyncSession = Depends(get_db)):
    """今日任务（含昨日未完成的汇总，便于打卡页展示）。"""
    today = date.today()
    actor = getattr(request.state, "actor", None)
    workspace_id = actor.workspace_id if actor else 1
    result = await db.execute(
        select(LearningTask).where(LearningTask.workspace_id == workspace_id)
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
async def update_task(task_id: int, body: TaskUpdate, request: Request, db: AsyncSession = Depends(get_db)):
    actor = getattr(request.state, "actor", None)
    workspace_id = actor.workspace_id if actor else 1
    task = await db.scalar(select(LearningTask).where(LearningTask.id == task_id, LearningTask.workspace_id == workspace_id))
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
            workspace_id=workspace_id,
            idempotency_key=f"task:{task.id}:completed",
        )
    await db.commit()
    await db.refresh(task)
    return task.to_dict()


@router.post("/{task_id}/actions")
async def act_on_task(task_id: int, body: TaskActionRequest, request: Request, db: AsyncSession = Depends(get_db)):
    actor = getattr(request.state, "actor", None)
    workspace_id = actor.workspace_id if actor else 1
    task = await db.scalar(select(LearningTask).where(LearningTask.id == task_id, LearningTask.workspace_id == workspace_id))
    if task is None:
        raise NotFoundError("task not found")
    transitions = {"start": "doing", "complete": "done", "skip": "skipped", "postpone": task.status, "undo": "todo"}
    if body.action not in transitions:
        raise AppError("unsupported task action", status_code=400, error_code="unsupported_task_action")
    key = request.headers.get("Idempotency-Key") or f"task-action:{task.id}:{body.action}:{task.status}:{body.scheduled_date}"
    existing = await db.scalar(select(TaskAction).where(TaskAction.idempotency_key == key).limit(1))
    if existing is not None:
        return {"task": task.to_dict(), "action": existing.action, "action_id": existing.id}
    previous = task.status
    if body.action == "postpone":
        task.scheduled_date = body.scheduled_date or (task.scheduled_date or date.today())
    else:
        task.status = transitions[body.action]
        task.completed_at = datetime.now() if task.status == "done" else None
    action = TaskAction(
        workspace_id=workspace_id,
        task_id=task.id,
        action=body.action,
        previous_status=previous,
        next_status=task.status,
        idempotency_key=key,
        metadata_json={"reason": body.reason, "scheduled_date": body.scheduled_date.isoformat() if body.scheduled_date else None},
    )
    db.add(action)
    await db.flush()
    event_type = {"start": "task.started", "complete": "task.completed", "skip": "task.skipped", "postpone": "task.postponed", "undo": "task.undone"}[body.action]
    await record_learning_event(
        db,
        event_type=event_type,
        source="tasks",
        subject=task.title,
        payload={"task_id": task.id, "status": task.status, "action": body.action, "reason": body.reason},
        workspace_id=workspace_id,
        idempotency_key=f"{key}:event",
    )
    await db.commit()
    await db.refresh(task)
    return {"task": task.to_dict(), "action": body.action, "action_id": action.id}
