"""审批测试：approve → draft 变 active；reject → draft 不变（对齐 /plans/{id}/approve 语义）。"""
from __future__ import annotations

import asyncio


async def _wait_status(client, run_id, target, timeout=12):
    body = None
    for _ in range(int(timeout / 0.1)):
        resp = await client.get(f"/api/agent/runs/{run_id}")
        body = resp.json()
        if body["status"] == target:
            return body
        await asyncio.sleep(0.1)
    raise AssertionError(f"run {run_id} 未到 {target}（当前 {body and body['status']}）")


async def _setup_and_run(client):
    resp = await client.post(
        "/api/targets", json={"title": "Python AI", "description": "目标", "is_active": True}
    )
    target_id = resp.json()["id"]
    resp = await client.post(
        "/api/agent/run",
        json={"intent": "plan_generate", "context": {"target_id": target_id}},
    )
    run_id = resp.json()["run_id"]
    await _wait_status(client, run_id, "awaiting_approval")
    return run_id


async def test_approve_activates_plan(client, monkeypatch):
    async def _fake_web_search(q, limit=5):
        return []

    monkeypatch.setattr("services.research._web_search", _fake_web_search)
    run_id = await _setup_and_run(client)

    resp = await client.post(f"/api/agent/runs/{run_id}/approve", json={"approved": True})
    assert resp.status_code == 200
    await _wait_status(client, run_id, "done")

    plans = (await client.get("/api/plans")).json()["plans"]
    assert len(plans) == 1
    assert plans[0]["status"] == "active"


async def test_reject_keeps_draft(client, monkeypatch):
    async def _fake_web_search(q, limit=5):
        return []

    monkeypatch.setattr("services.research._web_search", _fake_web_search)
    run_id = await _setup_and_run(client)

    resp = await client.post(f"/api/agent/runs/{run_id}/approve", json={"approved": False})
    assert resp.status_code == 200
    await _wait_status(client, run_id, "done")

    plans = (await client.get("/api/plans")).json()["plans"]
    assert len(plans) == 1
    assert plans[0]["status"] == "draft"


async def test_approve_not_awaiting_rejected(client, monkeypatch):
    """非 awaiting_approval 状态调 approve → 400。"""
    async def _fake_web_search(q, limit=5):
        return []

    monkeypatch.setattr("services.research._web_search", _fake_web_search)
    resp = await client.post(
        "/api/targets", json={"title": "Python AI", "description": "目标", "is_active": True}
    )
    target_id = resp.json()["id"]
    resp = await client.post(
        "/api/agent/run",
        json={"intent": "mri", "context": {}},
    )
    run_id = resp.json()["run_id"]
    await _wait_status(client, run_id, "done")  # mri 无 gate → 直接 done

    resp = await client.post(f"/api/agent/runs/{run_id}/approve", json={"approved": True})
    assert resp.status_code == 400
    assert resp.json()["error_code"] == "not_awaiting_approval"
