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


async def test_conversation_title_and_attachment_crud(client):
    conv_id = await _create_conv(client)

    renamed = await client.patch(
        f"/api/conversations/{conv_id}", json={"title": "Runtime 设计复盘"}
    )
    assert renamed.status_code == 200
    assert renamed.json()["conversation"]["title"] == "Runtime 设计复盘"

    uploaded = await client.post(
        f"/api/conversations/{conv_id}/attachments",
        files={"file": ("runtime.md", b"Event logs require idempotency keys for replay safety.", "text/markdown")},
    )
    assert uploaded.status_code == 201
    attachment = uploaded.json()["attachment"]
    assert attachment["name"] == "runtime.md"

    attachments = await client.get(f"/api/conversations/{conv_id}/attachments")
    assert [item["id"] for item in attachments.json()["attachments"]] == [attachment["id"]]

    removed = await client.delete(f"/api/conversations/{conv_id}/attachments/{attachment['id']}")
    assert removed.status_code == 200
    assert (await client.get(f"/api/conversations/{conv_id}/attachments")).json()["attachments"] == []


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


async def test_chat_sse_carries_seq_ts_epoch(client, monkeypatch):
    """ts/seq/epoch reducer：每个 _sse 事件统一带 seq/ts/epoch，原字段不变。"""
    from tests.fakes import FakeLLMClient
    import routers.conversations as conv_router

    monkeypatch.setattr(conv_router, "LLMClient", FakeLLMClient)
    await _setup_provider(client)
    conv_id = await _create_conv(client)

    resp = await client.post(f"/api/conversations/{conv_id}/chat", json={"content": "hi"})
    events = _parse_sse(resp.text)
    assert len(events) >= 3

    # seq 单调递增且无重复
    seqs = [e["seq"] for e in events]
    assert seqs == sorted(seqs) and len(set(seqs)) == len(seqs)
    # 每个事件带 ts（ISO 时间戳），epoch 同一连接一致
    assert all(e["ts"] for e in events)
    assert len({e["epoch"] for e in events}) == 1

    # 原事件 type 与 payload 字段保持
    assert events[0]["type"] == "message_start"
    assert events[0]["message_id"] > 0
    assert events[-1]["type"] == "done"
    assert "content" in events[-1]


async def test_chat_with_model_provider_composite_key(client, monkeypatch):
    """model@providerId 复合 key：命中指定 provider，无 key 时回退激活 provider。"""
    from tests.fakes import FakeLLMClient
    import routers.conversations as conv_router

    captured: dict = {}
    monkeypatch.setattr(
        conv_router, "LLMClient",
        lambda **kw: captured.update(kw) or FakeLLMClient(**kw),
    )

    # active: ollama fake-model；另建 deepseek（不激活）作为复合 key 目标
    await _setup_provider(client)
    await _setup_provider(
        client,
        name="DeepSeek 备用",
        provider_type="deepseek",
        model="deepseek-v4",
        is_active=False,
        api_key="sk-test-123",
    )

    conv_id = await _create_conv(client)
    resp = await client.post(
        f"/api/conversations/{conv_id}/chat",
        json={"content": "hi", "model": "deepseek-v4@DeepSeek 备用"},
    )
    assert resp.status_code == 200
    assert _parse_sse(resp.text)[-1]["type"] == "done"
    # 复合 key 命中 deepseek：模型取复合 key 的 model 部分，base_url 用 deepseek 预设
    assert captured["model"] == "deepseek-v4"
    assert captured["base_url"] == "https://api.deepseek.com/v1"

    # 无复合 key 回退激活 provider 及其默认模型
    conv2 = await _create_conv(client)
    resp2 = await client.post(f"/api/conversations/{conv2}/chat", json={"content": "hi"})
    assert resp2.status_code == 200
    assert captured["model"] == "fake-model"


async def test_chat_with_unknown_provider_in_composite_key(client, monkeypatch):
    """复合 key 的 providerId 解析不到时报 provider_not_found。"""
    from tests.fakes import FakeLLMClient
    import routers.conversations as conv_router

    monkeypatch.setattr(conv_router, "LLMClient", FakeLLMClient)
    await _setup_provider(client)
    conv_id = await _create_conv(client)

    resp = await client.post(
        f"/api/conversations/{conv_id}/chat",
        json={"content": "hi", "model": "some-model@不存在"},
    )
    assert resp.status_code == 400
    assert resp.json()["error_code"] == "provider_not_found"


def test_parse_model_provider_split():
    """parse_model_provider 移植 NextChat split(/@(?!.*@)/)：按最后一个 @ 切分。"""
    from services.llm.client import parse_model_provider

    assert parse_model_provider("gpt-4@OpenAi") == ("gpt-4", "OpenAi")
    assert parse_model_provider("claude-3-5-sonnet@20240620@Google") == (
        "claude-3-5-sonnet@20240620",
        "Google",
    )
    assert parse_model_provider("deepseek-v4") == ("deepseek-v4", None)
    assert parse_model_provider("model@") == ("model", None)


# ── fill_source_window：历史引用源回填（anything-llm fillSourceWindow）──


def test_fill_source_window_backfills_from_history(monkeypatch):
    """当前窗口未满时，用历史消息内容反向检索回填源片段，去重。"""
    import routers.conversations as conv_router

    current = [{"id": "cur-1", "title": "当前", "content": "当前资料", "topic": "x", "score": 0.9}]
    calls: list[str] = []

    def fake_search(query, k=3, topic=None):
        calls.append(query)
        if query.startswith("历史问题"):
            return [{"id": f"hist-{len(calls)}", "title": "历史", "content": "历史资料", "topic": "x", "score": 0.8}]
        return []

    monkeypatch.setattr(conv_router, "search", fake_search)
    history = [
        {"role": "user", "content": "历史问题一"},
        {"role": "assistant", "content": "历史回答"},
        {"role": "user", "content": "历史问题二"},
    ]
    out = conv_router.fill_source_window("当前问题", history=history, current_results=current)
    assert len(out) == 2
    assert all(r["id"].startswith("hist-") for r in out)
    # 只对历史消息内容做检索，不重复检索当前问题
    assert all(q != "当前问题" for q in calls)


def test_fill_source_window_window_full_returns_empty(monkeypatch):
    """当前检索已满 n_docs 时无需回填（不发起多余检索）。"""
    import routers.conversations as conv_router

    current = [
        {"id": f"cur-{i}", "title": "t", "content": "c", "topic": "x", "score": 0.9}
        for i in range(3)
    ]

    def fake_search(query, k=3, topic=None):
        raise AssertionError("窗口已满，不应再检索")

    monkeypatch.setattr(conv_router, "search", fake_search)
    assert (
        conv_router.fill_source_window("q", history=[{"role": "user", "content": "h"}], current_results=current)
        == []
    )


def test_fill_source_window_failure_safe(monkeypatch):
    """检索异常时返回空列表，不影响对话。"""
    import routers.conversations as conv_router

    def fake_search(query, k=3, topic=None):
        raise RuntimeError("知识库挂了")

    monkeypatch.setattr(conv_router, "search", fake_search)
    assert conv_router.fill_source_window("q", history=[{"role": "user", "content": "h"}]) == []


async def test_build_system_prompt_injects_history_sources_in_order(client, monkeypatch):
    """_build_system_prompt 注入顺序：薄弱点→知识库→历史引用源（fill_source_window 回填）。"""
    import routers.conversations as conv_router
    from core.database import AsyncSessionLocal
    from models.skill import SkillTopic

    # 当前问题只命中 1 条（窗口未满）→ 用历史消息反向检索回填 1 条
    def fake_search(query, k=3, topic=None):
        if "当前问题" in query:
            return [{"id": "cur-1", "title": "当前", "content": "当前资料", "topic": "x", "score": 0.9}]
        return [{"id": "hist-1", "title": "历史", "content": "历史资料", "topic": "x", "score": 0.8}]

    monkeypatch.setattr(conv_router, "search", fake_search)

    async with AsyncSessionLocal() as db:
        db.add(SkillTopic(name="薄弱概念", status="weak"))
        await db.commit()
        prompt = await conv_router._build_system_prompt(
            db,
            "当前问题",
            history=[
                {"role": "user", "content": "历史问题"},
                {"role": "assistant", "content": "历史回答"},
            ],
        )

    idx_weak = prompt.find("薄弱概念")
    idx_kb = prompt.find("相关学习资料")
    idx_hist = prompt.find("历史引用源")
    assert -1 < idx_weak < idx_kb < idx_hist
    assert "当前资料" in prompt  # 知识库段
    assert "历史资料" in prompt  # 历史引用源段
