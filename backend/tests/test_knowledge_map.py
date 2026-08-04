"""M5 升级：知识库归图谱节点 + 画像融合找缺口。

直接插库（SkillTopic/Material）构造场景，不经向量索引（避免 ONNX 依赖），
只测确定性映射与融合逻辑。
"""

from __future__ import annotations


async def _seed(client, topics: list[tuple[str, float, str]], materials: list[dict]):
    """插入图谱节点与资料。topics=(name, mastery, status)；materials 含 title/content/topic。"""
    from core.database import AsyncSessionLocal
    from models.material import Material
    from models.skill import SkillTopic

    async with AsyncSessionLocal() as db:
        for name, mastery, status in topics:
            db.add(SkillTopic(name=name, current_mastery=mastery, status=status))
        for i, m in enumerate(materials):
            db.add(
                Material(
                    content_hash=f"kh-{i}",
                    title=m["title"],
                    content=m.get("content", "内容 " * 20),
                    source="imported",
                    topic=m["topic"],
                )
            )
        await db.commit()


async def test_knowledge_gaps_covered_low_mastery(client):
    """知识库覆盖但掌握度低 → covered_low_mastery 缺口（不在未覆盖缺口里）。"""
    await _seed(
        client,
        topics=[("FastAPI", 0.2, "weak")],
        materials=[{"title": "FastAPI 笔记", "topic": "FastAPI"}],
    )

    body = (await client.get("/api/skills/knowledge-gaps")).json()
    gaps = body["gaps"]["covered_low_mastery"]
    assert any(g["topic"] == "FastAPI" for g in gaps)
    assert all(g["topic"] != "FastAPI" for g in body["gaps"]["uncovered_low_mastery"])
    # 覆盖记录
    row = next(r for r in body["coverage"] if r["topic"] == "FastAPI")
    assert row["covered"] is True
    assert row["material_count"] == 1
    # 无未映射资料
    assert body["unmapped_materials"] == []


async def test_knowledge_gaps_uncovered_low_mastery(client):
    """掌握度低且知识库未覆盖 → uncovered_low_mastery 缺口（缺资料）。"""
    await _seed(
        client,
        topics=[("LangGraph", 0.3, "weak")],
        materials=[],
    )

    body = (await client.get("/api/skills/knowledge-gaps")).json()
    assert any(g["topic"] == "LangGraph" for g in body["gaps"]["uncovered_low_mastery"])
    assert all(g["topic"] != "LangGraph" for g in body["gaps"]["covered_low_mastery"])
    row = next(r for r in body["coverage"] if r["topic"] == "LangGraph")
    assert row["covered"] is False
    assert row["material_count"] == 0


async def test_knowledge_coverage_topic_normalization(client):
    """topic 匹配大小写不敏感：资料 topic 'fastapi' 覆盖图谱节点 'FastAPI'。"""
    await _seed(
        client,
        topics=[("FastAPI", 0.2, "weak")],
        materials=[{"title": "小写 topic 笔记", "topic": "fastapi"}],
    )

    body = (await client.get("/api/skills/knowledge-gaps")).json()
    assert any(g["topic"] == "FastAPI" for g in body["gaps"]["covered_low_mastery"])


async def test_knowledge_gaps_noise_free(client):
    """非薄弱主题不被误报：已覆盖的 mastered 主题不是缺口。"""
    await _seed(
        client,
        topics=[("Pydantic", 0.98, "mastered")],
        materials=[{"title": "Pydantic 笔记", "topic": "Pydantic"}],
    )

    body = (await client.get("/api/skills/knowledge-gaps")).json()
    assert body["gaps"]["covered_low_mastery"] == []
    assert body["gaps"]["uncovered_low_mastery"] == []
    row = next(r for r in body["coverage"] if r["topic"] == "Pydantic")
    assert row["covered"] is True
    assert row["status"] == "mastered"


async def test_knowledge_gaps_empty(client):
    """无图谱节点时：空覆盖 + 空缺口（不报错）。"""
    body = (await client.get("/api/skills/knowledge-gaps")).json()
    assert body["coverage"] == []
    assert body["gaps"]["covered_low_mastery"] == []
    assert body["gaps"]["uncovered_low_mastery"] == []
    assert body["stats"]["graph_nodes"] == 0
