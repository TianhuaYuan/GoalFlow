from __future__ import annotations

import asyncio


async def _wait_status(client, run_id, target, timeout=12):
    body = None
    for _ in range(int(timeout / 0.1)):
        body = (await client.get(f"/api/agent/runs/{run_id}")).json()
        if body["status"] == target:
            return body
        await asyncio.sleep(0.1)
    raise AssertionError(f"run {run_id} 未到 {target}（当前 {body and body['status']}）")


async def _setup_approval_run(client, monkeypatch):
    async def _fake_web_search(q, limit=5):
        return []

    monkeypatch.setattr("services.research._web_search", _fake_web_search)
    target = await client.post(
        "/api/targets", json={"title": "Python AI", "description": "目标", "is_active": True}
    )
    run = await client.post(
        "/api/agent/run",
        json={"intent": "plan_generate", "context": {"target_id": target.json()["id"]}},
    )
    run_id = run.json()["run_id"]
    await _wait_status(client, run_id, "awaiting_approval")
    return run_id


async def test_concurrent_approve_only_one_request_wins(client, monkeypatch):
    run_id = await _setup_approval_run(client, monkeypatch)
    responses = await asyncio.gather(
        client.post(f"/api/agent/runs/{run_id}/approve", json={"approved": True}),
        client.post(f"/api/agent/runs/{run_id}/approve", json={"approved": True}),
    )

    assert sum(response.status_code == 200 for response in responses) == 1
    assert all(response.status_code in {200, 400, 409} for response in responses)
    await _wait_status(client, run_id, "done")


async def test_cancel_after_terminal_state_is_idempotent(client):
    response = await client.post("/api/agent/run", json={"intent": "mri", "context": {}})
    run_id = response.json()["run_id"]
    await _wait_status(client, run_id, "done")

    cancelled = await client.post(f"/api/agent/runs/{run_id}/cancel")
    assert cancelled.status_code == 200
    assert cancelled.json()["status"] == "done"
