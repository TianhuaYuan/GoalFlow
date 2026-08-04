"""M7：能力图谱播种/构建 + Obsidian 库生成 + 导出（CSV/PDF/备份 zip）。"""

from __future__ import annotations

import zipfile


async def test_skill_graph_seed_and_build(client):
    """从计划播种图谱 → 节点（阶段）+ prerequisite 边。"""
    target_id = (await client.post("/api/targets", json={"title": "学 AI", "description": "x", "is_active": True})).json()["id"]
    await client.post("/api/plans/generate", json={"target_id": target_id})

    seed = (await client.post("/api/skills/seed")).json()
    graph = (await client.get("/api/skills/graph")).json()
    assert len(graph["nodes"]) >= 3  # 模板 3 阶段
    assert len(graph["edges"]) >= 2  # 阶段间 prerequisite 边
    assert seed["created"] >= 3


async def test_obsidian_vault_export(client):
    """生成 Obsidian 库 zip：含 MOC + 主题笔记（wikilink）。"""
    # 先造数据
    target_id = (await client.post("/api/targets", json={"title": "学 AI", "description": "x", "is_active": True})).json()["id"]
    await client.post("/api/plans/generate", json={"target_id": target_id})
    await client.post("/api/skills/seed")
    # 一个错误作答产生盲区
    gen = (await client.post("/api/quiz/generate", json={"topic": "FastAPI", "count": 2})).json()["questions"]
    choice = next(q for q in gen if q["options"])
    await client.post("/api/quiz/attempts", json={"question_id": choice["id"], "user_answer": "Z"})
    await client.post("/api/blindspots/analyze")

    resp = await client.post("/api/export/obsidian")
    assert resp.status_code == 200
    assert "zip" in resp.headers["content-type"]

    zf = zipfile.ZipFile(__import__("io").BytesIO(resp.content))
    names = zf.namelist()
    assert "MOC.md" in names
    # 有主题笔记与盲区笔记
    assert any(n.endswith(".md") for n in names)
    assert "blindspots.md" in names


async def test_mastery_csv_export(client):
    resp = await client.get("/api/export/mastery.csv")
    assert resp.status_code == 200
    assert "text/csv" in resp.headers["content-type"]
    assert "topic" in resp.text


async def test_mastery_pdf_export(client):
    resp = await client.get("/api/export/mastery.pdf")
    assert resp.status_code == 200
    assert "application/pdf" in resp.headers["content-type"]
    assert resp.content.startswith(b"%PDF")


async def test_backup_zip(client):
    resp = await client.post("/api/export/backup")
    assert resp.status_code == 200
    assert "application/zip" in resp.headers["content-type"]
    zf = zipfile.ZipFile(__import__("io").BytesIO(resp.content))
    # 备份含数据库文件
    assert any(n.startswith("data/") and n.endswith(".db") for n in zf.namelist())
