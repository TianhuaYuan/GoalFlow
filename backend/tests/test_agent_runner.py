"""Agent 编排集成测试：启动 → 轮询至 done → SSE 事件回放 → cancel。"""
from __future__ import annotations

import asyncio

from core.database import AsyncSessionLocal
from models.quiz import QuizAttempt, QuizQuestion


async def _wait_status(client, run_id, target, timeout=12):
    body = None
    for _ in range(int(timeout / 0.1)):
        resp = await client.get(f"/api/agent/runs/{run_id}")
        body = resp.json()
        if body["status"] == target:
            return body
        await asyncio.sleep(0.1)
    raise AssertionError(f"run {run_id} 未到 {target}（当前 {body and body['status']}）")


async def _seed_attempts(n: int = 2) -> None:
    async with AsyncSessionLocal() as db:
        for i in range(n):
            q = QuizQuestion(topic=f"t{i}", question=f"问题 {i}", answer="答案", explanation="")
            db.add(q)
            await db.flush()
            db.add(
                QuizAttempt(
                    question_id=q.id, topic=f"t{i}", user_answer="错", score=0.3, is_correct=False
                )
            )
        await db.commit()


async def test_mri_run_done(client):
    """启动 mri → 轮询至 done；state_snapshot 有聚合结果。"""
    await _seed_attempts(2)
    resp = await client.post("/api/agent/run", json={"intent": "mri", "context": {}})
    assert resp.status_code == 201
    body = resp.json()
    run_id = body["run_id"]
    assert body["thread_id"].startswith(f"run-{run_id}-")

    done = await _wait_status(client, run_id, "done")
    assert done["status"] == "done"
    assert done["state_snapshot"]["count"] == 1  # 2 条错答归 1 类缺口


async def test_obsidian_export_run_done(client):
    """obsidian_export → done，vault_path + count 落 state_snapshot。"""
    resp = await client.post("/api/agent/run", json={"intent": "obsidian_export", "context": {}})
    run_id = resp.json()["run_id"]
    done = await _wait_status(client, run_id, "done")
    assert done["status"] == "done"
    assert done["state_snapshot"]["vault_path"]
    assert done["state_snapshot"]["count"] >= 0


async def test_stream_replay(client):
    """SSE 回放：node_start/node_end/run_status/complete 事件齐全。"""
    resp = await client.post("/api/agent/run", json={"intent": "mri", "context": {}})
    run_id = resp.json()["run_id"]
    await _wait_status(client, run_id, "done")

    async with client.stream("GET", f"/api/agent/stream/{run_id}") as s:
        text = (await s.aread()).decode("utf-8")
    assert "event: node_start" in text
    assert "event: node_end" in text
    assert "event: run_status" in text
    assert "event: complete" in text

    detail = (await client.get(f"/api/agent/runs/{run_id}")).json()
    events = detail["events"]
    node_starts = {
        e["payload"]["node"]: e["payload"]["event_id"]
        for e in events
        if e["type"] == "node_start" and e["payload"].get("node")
    }
    node_ends = [e for e in events if e["type"] == "node_end"]
    assert events
    assert all(e["payload"].get("event_id") for e in events)
    assert all(isinstance(e["payload"].get("event_seq"), int) for e in events)
    assert all(
        isinstance(e["payload"].get("latency_ms"), int)
        for e in events
        if e["type"] == "node_end"
    )
    assert any(
        e["payload"].get("parent_event_id") == node_starts.get(e["payload"].get("node"))
        for e in node_ends
    )
    assert any(
        e["payload"].get("evaluation", {}).get("evaluator") == "evidence_judge"
        for e in node_ends
    )

    first_seq = min(e["payload"]["event_seq"] for e in events)
    async with client.stream("GET", f"/api/agent/stream/{run_id}?after={first_seq}") as s:
        resumed_mid_run = (await s.aread()).decode("utf-8")
    assert "event: node_end" in resumed_mid_run
    assert "event: complete" in resumed_mid_run

    last_seq = max(e["payload"]["event_seq"] for e in events)
    async with client.stream("GET", f"/api/agent/stream/{run_id}?after={last_seq}") as s:
        resumed = (await s.aread()).decode("utf-8")
    assert "event: complete" in resumed
    assert "event: node_end" not in resumed


async def test_cancel_running(client, monkeypatch):
    """运行中 cancel → cancelled（用慢 LLM 拖住运行）。"""
    import routers.agent as agent_router
    from tests.fakes import SlowLLM

    async def fake_get_llm_client(db):
        return SlowLLM(delay=10.0)

    monkeypatch.setattr(agent_router, "get_llm_client", fake_get_llm_client)
    await _seed_attempts(2)

    resp = await client.post("/api/agent/run", json={"intent": "mri", "context": {}})
    run_id = resp.json()["run_id"]
    await asyncio.sleep(0.3)  # 等后台任务真正启动

    resp = await client.post(f"/api/agent/runs/{run_id}/cancel")
    assert resp.status_code == 200
    body = await _wait_status(client, run_id, "cancelled")
    assert body["status"] == "cancelled"


async def test_agent_persists_context_memory_and_enforces_tool_policy(client):
    """Run metadata must be auditable and an explicit tool policy must deny non-matching workers."""
    resp = await client.post(
        "/api/agent/run",
        json={
            "intent": "mri",
            "context": {"topic": "asyncio", "allowed_tools": ["not_allowed"]},
        },
    )
    run_id = resp.json()["run_id"]
    done = await _wait_status(client, run_id, "done")
    meta = done["state_snapshot"]["_meta"]
    assert meta["context"] == {"topic": "asyncio", "allowed_tools": ["not_allowed"]}
    assert meta["memory"][0]["worker"] == "pattern_miner"
    assert meta["memory"][0]["status"] == "degraded"
