from datetime import datetime, timedelta

from core.database import AsyncSessionLocal
from models.agent import AgentRun
from services.agent.runner import recover_stale_runs


async def test_stale_agent_run_becomes_recoverable(client):
    async with AsyncSessionLocal() as db:
        run = AgentRun(
            thread_id="stale-thread",
            intent="mri",
            status="running",
            owner_id="dead-worker",
            lease_until=datetime.utcnow() - timedelta(seconds=1),
        )
        db.add(run)
        await db.commit()
        run_id = run.id

    assert await recover_stale_runs() == 1

    async with AsyncSessionLocal() as db:
        recovered = await db.get(AgentRun, run_id)
        assert recovered.status == "recoverable"
        assert recovered.owner_id is None
        assert recovered.lease_until is None


async def test_completed_agent_run_releases_lease(client):
    response = await client.post("/api/agent/run", json={"intent": "mri", "context": {}})
    run_id = response.json()["run_id"]

    import asyncio

    for _ in range(120):
        run = (await client.get(f"/api/agent/runs/{run_id}")).json()
        if run["status"] == "done":
            assert run["attempt"] >= 1
            assert run["owner_id"] is None
            assert run["lease_until"] is None
            return
        await asyncio.sleep(0.1)

    raise AssertionError("agent run did not complete")
