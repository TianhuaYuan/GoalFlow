from core.database import AsyncSessionLocal
from models.agent import AgentActionExecution, AgentRun
from models.target import LearningTarget, LearningPlan
from services.agent.workers.registry import WORKERS
from sqlalchemy import select


async def test_planner_action_reuses_result_for_same_run(client):
    async with AsyncSessionLocal() as db:
        target = LearningTarget(title="Python AI", description="目标", status="active")
        db.add(target)
        run = AgentRun(thread_id="action-run", intent="plan_generate", status="running")
        db.add(run)
        await db.commit()
        target_id = target.id
        run_id = run.id

    worker = WORKERS["planner"](None, AsyncSessionLocal)
    first = await worker.run({"target_id": target_id, "_run_id": run_id})
    second = await worker.run({"target_id": target_id, "_run_id": run_id})

    assert first["ok"] is True
    assert second["ok"] is True
    assert first["output"] == second["output"]

    async with AsyncSessionLocal() as db:
        plans = (await db.execute(select(LearningPlan))).scalars().all()
        executions = (await db.execute(select(AgentActionExecution))).scalars().all()
        assert len(plans) == 1
        assert len(executions) == 1
        assert executions[0].status == "succeeded"
