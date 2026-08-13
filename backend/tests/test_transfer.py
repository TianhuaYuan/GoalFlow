"""M5+：迁移探针（飞轮第④步）——盲区换新场景复测，量化改善。"""

from __future__ import annotations


async def _make_blindspot(client) -> int:
    """制造一个盲区（答错 + MRI 分析），返回 blindspot id。"""
    gen = (await client.post("/api/quiz/generate", json={"topic": "FastAPI", "count": 2})).json()["questions"]
    choice = next(q for q in gen if q["options"])
    await client.post("/api/quiz/attempts", json={"question_id": choice["id"], "user_answer": "Z"})
    profiles = (await client.post("/api/blindspots/analyze")).json()["profiles"]
    assert profiles, "应有盲区"
    return profiles[0]["id"]


async def test_transfer_probe_fallback(client):
    """无 LLM：迁移探针生成模板题（仍可作答）。"""
    bid = await _make_blindspot(client)
    resp = await client.post(f"/api/blindspots/{bid}/probe")
    assert resp.status_code == 200
    body = resp.json()
    assert body["question"]
    assert "迁移应用" in body["question"]


async def test_transfer_answer_and_progress(client):
    """作答 → 记录得分 → 改善曲线出现。"""
    bid = await _make_blindspot(client)
    probe = (await client.post(f"/api/blindspots/{bid}/probe")).json()

    ans = await client.post(
        f"/api/blindspots/{bid}/answer",
        json={"question": probe["question"], "user_answer": "先识别边界条件，再考虑异常场景"},
    )
    assert ans.status_code == 200
    body = ans.json()
    assert body["score"] == 0.5  # 无 LLM 中性
    assert body["evaluated_by"] == "code"

    progress = (await client.get(f"/api/blindspots/{bid}/progress")).json()
    assert progress["count"] == 1
    assert progress["points"][0]["score"] == 50


async def test_transfer_probe_with_llm(client, monkeypatch):
    """有 LLM：迁移判卷走证据化评分。"""
    # 先无 LLM 造盲区（模板出题），避免 FakeLLM 泄漏到 quiz/generate 影响题目生成
    bid = await _make_blindspot(client)

    from tests.fakes import FakeLLMClient
    import services.llm.client as llm_client_svc

    eval_json = (
        '{"score_points": [{"point": "应用了盲区教训", "quote": "边界条件", "score": 1, "max": 1},'
        '{"point": "考虑异常", "quote": "异常场景", "score": 1, "max": 1}],'
        '"feedback": "迁移成功"}'
    )

    async def fake_chat(self, messages, temperature=0.3):
        from services.llm.client import LLMUsage
        return eval_json, LLMUsage(prompt_tokens=20, completion_tokens=10)

    monkeypatch.setattr(FakeLLMClient, "chat", fake_chat)
    monkeypatch.setattr(llm_client_svc, "LLMClient", FakeLLMClient)
    await client.post(
        "/api/llm/providers",
        json={"name": "Fake", "provider_type": "ollama", "model": "m", "is_active": True},
    )

    probe = (await client.post(f"/api/blindspots/{bid}/probe")).json()
    ans = await client.post(
        f"/api/blindspots/{bid}/answer",
        json={"question": probe["question"], "user_answer": "我先识别边界条件，再处理异常场景"},
    )
    assert ans.status_code == 200
    assert ans.json()["score"] == 1.0
    assert ans.json()["evidence_failures"] == 0
