"""M1：会话 CRUD + SSE 流式问答 + token 用量记录（FakeLLM）。"""

from __future__ import annotations

import json


def _parse_sse(text: str) -> list[dict]:
    events = []
    for line in text.splitlines():
        if line.startswith("data: "):
            events.append(json.loads(line[len("data: "):]))
    return events


async def _setup_provider(client, **overrides) -> int:
    payload = {
        "name": "Fake",
        "provider_type": "ollama",  # 不需要 key，纯 FakeLLM
        "model": "fake-model",
        "is_active": True,
    }
    payload.update(overrides)
    resp = await client.post("/api/llm/providers", json=payload)
    return resp.json()["id"]


async def _create_conv(client) -> int:
    resp = await client.post("/api/conversations", json={})
    return resp.json()["conversation"]["id"]


async def test_conversation_crud(client):
    # 创建
    conv = (await client.post("/api/conversations", json={"title": "第一课"})).json()
    conv_id = conv["conversation"]["id"]
    assert conv["conversation"]["title"] == "第一课"

    # 列表
    listing = (await client.get("/api/conversations")).json()
    assert any(c["id"] == conv_id and c["message_count"] == 0 for c in listing["conversations"])

    # 详情（空消息）
    detail = (await client.get(f"/api/conversations/{conv_id}")).json()
    assert detail["messages"] == []

    # 删除
    assert (await client.delete(f"/api/conversations/{conv_id}")).status_code == 200
    assert (await client.get(f"/api/conversations/{conv_id}")).status_code == 404


async def test_chat_requires_provider(client):
    conv_id = await _create_conv(client)
    resp = await client.post(f"/api/conversations/{conv_id}/chat", json={"content": "hi"})
    assert resp.status_code == 400
    assert resp.json()["error_code"] == "provider_not_configured"


async def test_chat_sse_flow_and_usage(client, monkeypatch):
    from tests.fakes import FakeLLMClient
    import routers.conversations as conv_router

    monkeypatch.setattr(conv_router, "LLMClient", FakeLLMClient)
    await _setup_provider(client)
    conv_id = await _create_conv(client)

    resp = await client.post(f"/api/conversations/{conv_id}/chat", json={"content": "你好"})
    assert resp.status_code == 200

    events = _parse_sse(resp.text)
    types = [e["type"] for e in events]
    assert types[0] == "message_start"
    assert "token" in types
    assert types[-1] == "done"

    full = "".join(e["delta"] for e in events if e["type"] == "token")
    assert full == "你好，我是 Cortex。"

    done = next(e for e in events if e["type"] == "done")
    assert done["usage"]["total_tokens"] == 30  # 20 prompt + 10 completion

    # 消息已持久化（user + assistant）
    detail = (await client.get(f"/api/conversations/{conv_id}")).json()
    roles = [m["role"] for m in detail["messages"]]
    assert roles == ["user", "assistant"]
    assert detail["messages"][1]["content"] == "你好，我是 Cortex。"

    # token 用量已按功能标签记录
    summary = (await client.get("/api/usage/summary")).json()
    assert summary["total_tokens"] == 30
    chat_feature = next(f for f in summary["by_feature"] if f["feature"] == "对话")
    assert chat_feature["total_tokens"] == 30
    assert chat_feature["percentage"] == 100.0


async def test_chat_stream_error_marks_message(client, monkeypatch):
    from tests.fakes import FakeLLMClient
    import routers.conversations as conv_router

    fake = FakeLLMClient()
    fake.fail_on_stream = RuntimeError("LLM 挂了")
    monkeypatch.setattr(conv_router, "LLMClient", lambda **kw: fake)

    await _setup_provider(client)
    conv_id = await _create_conv(client)

    resp = await client.post(f"/api/conversations/{conv_id}/chat", json={"content": "x"})
    events = _parse_sse(resp.text)
    assert events[-1]["type"] == "error"

    # 会话上下文仍带用户消息，assistant 占位保留（部分内容或空）
    detail = (await client.get(f"/api/conversations/{conv_id}")).json()
    roles = [m["role"] for m in detail["messages"]]
    assert roles == ["user", "assistant"]
