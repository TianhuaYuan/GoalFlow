"""M5：知识库双通道 —— 生成/导入/检索/纠错/去重。"""

from __future__ import annotations


async def test_import_and_search(client):
    """导入资料 → 落库 + 向量索引 → 语义检索命中。"""
    content = "FastAPI 是一个现代 Python Web 框架，基于 Starlette 与 Pydantic，原生支持异步与类型标注。"
    r = await client.post(
        "/api/materials/import",
        json={"title": "FastAPI 笔记", "content": content, "topic": "FastAPI"},
    )
    assert r.status_code == 200
    assert r.json()["material"]["source"] == "imported"

    s = await client.get("/api/materials/search", params={"q": "Python web 框架 异步"})
    assert s.status_code == 200
    results = s.json()["results"]
    assert len(results) >= 1
    assert "FastAPI 笔记" in results[0]["title"]


async def test_generate_material_fallback(client):
    """无 LLM 时生成资料走模板，仍落库 + 可溯源字段。"""
    r = await client.post("/api/materials/generate", json={"topic": "LangGraph"})
    assert r.status_code == 200
    body = r.json()
    assert body["material"]["source"] == "generated"
    assert body["material"]["topic"] == "LangGraph"
    assert body["material"]["title"]


async def test_import_deduplicated(client):
    """同一内容重复导入 → 去重，不重复入库。"""
    payload = {"title": "去重测试", "content": "这是一段完全唯一的测试内容 abcdefghijklmn", "topic": "t"}
    first = (await client.post("/api/materials/import", json=payload)).json()
    second = (await client.post("/api/materials/import", json=payload)).json()
    assert first["deduplicated"] is False
    assert second["deduplicated"] is True
    assert second["material"]["id"] == first["material"]["id"]


async def test_feedback_marks_wrong(client):
    """纠错反馈：内容有误 → 从向量索引移除（原记录保留溯源）。"""
    r = await client.post(
        "/api/materials/import",
        json={"title": "错误资料", "content": "这段内容将被标记为错误 example 12345", "topic": "x"},
    )
    mid = r.json()["material"]["id"]
    resp = await client.post(f"/api/materials/{mid}/feedback", json={"correct": False})
    assert resp.status_code == 200
    assert resp.json()["removed_from_index"] is True
