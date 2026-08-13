"""M2：onboarding 引导（配 LLM → 设目标 → 首次启动走通）+ 画像 + 目标。"""

from __future__ import annotations


async def test_onboarding_status_initial(client):
    resp = await client.get("/api/onboarding/status")
    assert resp.status_code == 200
    body = resp.json()
    assert body == {"done": False, "has_provider": False, "has_target": False}


async def test_complete_onboarding_creates_profile_and_target(client):
    # 先配置 provider
    provider_resp = await client.post(
        "/api/llm/providers",
        json={"name": "DeepSeek", "provider_type": "deepseek", "api_key": "sk-x", "model": "deepseek-v4-flash"},
    )
    provider_id = provider_resp.json()["id"]

    # 提交 onboarding
    resp = await client.post(
        "/api/onboarding/complete",
        json={
            "goal": "半年入门 Python AI Agent 应用开发",
            "nickname": "Tianhua",
            "background": "2027届软工大三",
            "provider_id": provider_id,
        },
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["done"] is True
    assert body["has_provider"] is True
    assert body["has_target"] is True

    # profile 已落库
    profile = (await client.get("/api/profile")).json()
    assert profile["onboarding_done"] is True
    assert profile["goal"] == "半年入门 Python AI Agent 应用开发"
    assert profile["nickname"] == "Tianhua"

    # 目标已创建且激活
    targets = (await client.get("/api/targets")).json()
    assert len(targets["targets"]) == 1
    assert targets["targets"][0]["is_active"] is True
    assert "AI Agent" in targets["targets"][0]["title"]

    # provider 已被激活
    listing = (await client.get("/api/llm/providers")).json()
    active = [p for p in listing["providers"] if p["is_active"]]
    assert [p["id"] for p in active] == [provider_id]

    # 状态变为已完成
    status = (await client.get("/api/onboarding/status")).json()
    assert status["done"] is True


async def test_complete_onboarding_without_provider(client):
    resp = await client.post(
        "/api/onboarding/complete",
        json={"goal": "学好 FastAPI"},
    )
    assert resp.status_code == 200
    assert resp.json()["done"] is True
    assert resp.json()["has_provider"] is False  # 允许不配 provider 也能先设目标


async def test_update_profile(client):
    await client.post("/api/onboarding/complete", json={"goal": "目标A"})
    resp = await client.put("/api/profile", json={"style_preference": "喜欢对比总结"})
    assert resp.status_code == 200
    assert resp.json()["style_preference"] == "喜欢对比总结"


async def test_target_switch_active(client):
    await client.post("/api/onboarding/complete", json={"goal": "目标A"})
    t2 = (
        await client.post(
            "/api/targets", json={"title": "目标B", "description": "第二个目标", "is_active": True}
        )
    ).json()

    active = (await client.get("/api/targets/active")).json()
    assert active["target"]["id"] == t2["id"]

    # 归档 t2 并切回 t1（重新激活通过 PUT is_active）
    await client.put(f"/api/targets/{t2['id']}", json={"status": "archived", "is_active": False})
    targets = (await client.get("/api/targets")).json()
    t1 = next(t for t in targets["targets"] if t["id"] != t2["id"])
    updated = (await client.put(f"/api/targets/{t1['id']}", json={"is_active": True})).json()
    assert updated["is_active"] is True

    active = (await client.get("/api/targets/active")).json()
    assert active["target"]["id"] == t1["id"]
