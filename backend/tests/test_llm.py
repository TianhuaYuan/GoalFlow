"""M1：LLM provider CRUD + 测试连接（FakeLLM，不依赖真实 key）。"""

from __future__ import annotations

import pytest


def _create_payload(**overrides) -> dict:
    payload = {
        "name": "我的 DeepSeek",
        "provider_type": "deepseek",
        "api_key": "sk-test-123",
        "model": "deepseek-v4-flash",
        "is_active": True,
    }
    payload.update(overrides)
    return payload


async def test_create_provider_uses_preset_base_url(client):
    resp = await client.post("/api/llm/providers", json=_create_payload())
    assert resp.status_code == 200
    body = resp.json()
    assert body["base_url"] == "https://api.deepseek.com/v1"  # 自动补全预设地址
    assert body["is_active"] is True
    assert body["id"] > 0


async def test_create_provider_custom_type_requires_base_url(client):
    resp = await client.post(
        "/api/llm/providers",
        json={"name": "自定义", "provider_type": "weird", "model": "x"},
    )
    assert resp.status_code == 400
    assert resp.json()["error_code"] == "app_error"


async def test_list_and_get_provider(client):
    created = (await client.post("/api/llm/providers", json=_create_payload())).json()
    pid = created["id"]

    listing = (await client.get("/api/llm/providers")).json()
    assert any(p["id"] == pid for p in listing["providers"])
    # 列表默认不含 api_key（隐私）
    listed = next(p for p in listing["providers"] if p["id"] == pid)
    assert "api_key" not in listed

    # 详情同样打码：接口只回 masked_api_key，明文只在服务端
    detail = (await client.get(f"/api/llm/providers/{pid}")).json()
    assert detail["masked_api_key"] == "sk-t…-123"
    assert "api_key" not in detail


async def test_active_is_single_choice(client):
    p1 = (await client.post("/api/llm/providers", json=_create_payload(name="P1", is_active=True))).json()
    p2 = (await client.post("/api/llm/providers", json=_create_payload(name="P2", is_active=True))).json()

    # 后激活的 P2 是唯一 active
    listing = (await client.get("/api/llm/providers")).json()
    active = [p for p in listing["providers"] if p["is_active"]]
    assert [p["id"] for p in active] == [p2["id"]]

    # 把 P1 重新激活后，P2 应被取消
    await client.put(f"/api/llm/providers/{p1['id']}", json={"is_active": True})
    listing = (await client.get("/api/llm/providers")).json()
    active = [p for p in listing["providers"] if p["is_active"]]
    assert [p["id"] for p in active] == [p1["id"]]
    p2_after = next(p for p in listing["providers"] if p["id"] == p2["id"])
    assert p2_after["is_active"] is False


async def test_update_provider(client):
    created = (await client.post("/api/llm/providers", json=_create_payload())).json()
    pid = created["id"]
    resp = await client.put(f"/api/llm/providers/{pid}", json={"model": "deepseek-v4-pro"})
    assert resp.status_code == 200
    assert resp.json()["model"] == "deepseek-v4-pro"


async def test_delete_provider(client):
    created = (await client.post("/api/llm/providers", json=_create_payload())).json()
    pid = created["id"]
    resp = await client.delete(f"/api/llm/providers/{pid}")
    assert resp.status_code == 200
    resp = await client.get(f"/api/llm/providers/{pid}")
    assert resp.status_code == 404


async def test_test_provider_success(client, monkeypatch):
    from tests.fakes import FakeLLMClient
    import routers.llm as llm_router

    monkeypatch.setattr(llm_router, "LLMClient", FakeLLMClient)
    created = (await client.post("/api/llm/providers", json=_create_payload())).json()
    pid = created["id"]

    resp = await client.post(f"/api/llm/providers/{pid}/test")
    assert resp.status_code == 200
    body = resp.json()
    assert body["ok"] is True
    assert body["usage"]["total_tokens"] == 15


async def test_test_provider_failure(client, monkeypatch):
    from tests.fakes import FakeLLMClient
    import routers.llm as llm_router

    fake = FakeLLMClient()
    fake.fail_on_chat = TimeoutError("连接超时")
    monkeypatch.setattr(llm_router, "LLMClient", lambda **kw: fake)

    created = (await client.post("/api/llm/providers", json=_create_payload())).json()
    pid = created["id"]
    resp = await client.post(f"/api/llm/providers/{pid}/test")
    assert resp.status_code == 502
    assert resp.json()["error_code"] == "llm_connect_failed"
