"""HIL/checkpoint 测试：plan_generate 打断 → awaiting_approval → 通用 resume → done。

核心断言：
- interrupt 事件落库（payload.type == "plan_approve"）
- resume 后 planner 节点不重跑 → 计划数量恒为 1（副作用不双执行）
"""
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


async def _setup_target(client) -> int:
    resp = await client.post(
        "/api/targets", json={"title": "Python AI", "description": "目标", "is_active": True}
    )
    return resp.json()["id"]


async def test_plan_generate_interrupts_at_approval(client, monkeypatch):
    """plan_generate 在 plan_gate 打断：run 到 awaiting_approval，interrupt 事件落库。"""
    async def _fake_web_search(q, limit=5):
        return []

    monkeypatch.setattr("services.research._web_search", _fake_web_search)
    target_id = await _setup_target(client)
    resp = await client.post(
        "/api/agent/run",
        json={"intent": "plan_generate", "context": {"target_id": target_id}},
    )
    run_id = resp.json()["run_id"]

    body = await _wait_status(client, run_id, "awaiting_approval")
    assert body["status"] == "awaiting_approval"

    # interrupt 事件存在且 payload 带计划摘要
    interrupts = [e for e in body["events"] if e["type"] == "interrupt"]
    assert len(interrupts) == 1
    assert interrupts[0]["payload"]["type"] == "plan_approve"
    assert interrupts[0]["payload"]["plan_id"] > 0
    assert interrupts[0]["payload"]["title"]


async def test_resume_completes_and_side_effect_once(client, monkeypatch):
    """通用 resume（非 approve 端点）→ done；planner 不重跑，计划恒 1 条 draft→active。"""
    async def _fake_web_search(q, limit=5):
        return []

    monkeypatch.setattr("services.research._web_search", _fake_web_search)
    target_id = await _setup_target(client)
    resp = await client.post(
        "/api/agent/run",
        json={"intent": "plan_generate", "context": {"target_id": target_id}},
    )
    run_id = resp.json()["run_id"]
    await _wait_status(client, run_id, "awaiting_approval")

    # 打断时计划 1 条 draft
    plans = (await client.get("/api/plans")).json()["plans"]
    assert len(plans) == 1
    assert plans[0]["status"] == "draft"

    # 通用 resume 传 {approved: True}
    resp = await client.post(f"/api/agent/runs/{run_id}/resume", json={"value": {"approved": True}})
    assert resp.status_code == 200
    body = await _wait_status(client, run_id, "done")
    assert body["status"] == "done"

    # 副作用不双执行：计划仍 1 条，且已 active
    plans = (await client.get("/api/plans")).json()["plans"]
    assert len(plans) == 1
    assert plans[0]["status"] == "active"


async def test_concurrent_resume_only_one_request_wins(client, monkeypatch):
    """resume 的 CAS 状态转换阻止同一个 checkpoint 被并发消费两次。"""
    async def _fake_web_search(q, limit=5):
        return []

    monkeypatch.setattr("services.research._web_search", _fake_web_search)
    target_id = await _setup_target(client)
    resp = await client.post(
        "/api/agent/run",
        json={"intent": "plan_generate", "context": {"target_id": target_id}},
    )
    run_id = resp.json()["run_id"]
    await _wait_status(client, run_id, "awaiting_approval")

    responses = await asyncio.gather(
        client.post(f"/api/agent/runs/{run_id}/resume", json={"value": {"approved": True}}),
        client.post(f"/api/agent/runs/{run_id}/resume", json={"value": {"approved": True}}),
    )

    assert sum(response.status_code == 200 for response in responses) == 1
    assert all(response.status_code in {200, 409} for response in responses)
    await _wait_status(client, run_id, "done")
    plans = (await client.get("/api/plans")).json()["plans"]
    assert len(plans) == 1
