"""M5 灵魂测试：跨概念盲区聚类（认知模式 MRI）。

制造多个不同 topic 的错误作答 → analyze → 聚合出盲区画像。
无 LLM 时确定性 fallback 归到机制黑箱类。
"""

from __future__ import annotations


async def _make_wrong(client, topic: str) -> None:
    """为某 topic 出一道选择题并答错。"""
    gen = (
        await client.post("/api/quiz/generate", json={"topic": topic, "count": 2})
    ).json()["questions"]
    choice = next(q for q in gen if q["options"])
    await client.post("/api/quiz/attempts", json={"question_id": choice["id"], "user_answer": "Z"})


async def test_mri_cross_topic_aggregation(client):
    """跨概念答错 → 聚合出盲区画像（无 LLM fallback 归到机制黑箱）。"""
    for topic in ("FastAPI", "LangGraph", "SQLAlchemy"):
        await _make_wrong(client, topic)

    resp = await client.post("/api/blindspots/analyze")
    assert resp.status_code == 200
    body = resp.json()
    assert body["count"] >= 1
    assert body["used_llm"] is False

    profiles = body["profiles"]
    # fallback 归到 mechanism_blackbox
    assert any(p["pattern_type"] == "mechanism_blackbox" for p in profiles)
    # 证据含跨主题的错误（≥2 个不同 topic）
    bb = next(p for p in profiles if p["pattern_type"] == "mechanism_blackbox")
    topics_in_evidence = {e["topic"] for e in bb["evidence"]}
    assert len(topics_in_evidence) >= 2  # 跨概念聚类成立

    # 报告可查
    report = (await client.get("/api/blindspots")).json()
    assert len(report["profiles"]) == body["count"]


async def test_mri_no_errors_yields_empty(client):
    """没有错误作答时，analyze 返回空。"""
    resp = await client.post("/api/blindspots/analyze")
    assert resp.status_code == 200
    assert resp.json()["count"] == 0


async def test_mri_confirm_existing_profile(client):
    """同一盲区再次出现 → 状态升级为 confirmed，严重度提升。"""
    for _ in range(2):
        await _make_wrong(client, "Pydantic")
        await _make_wrong(client, "Docker")
        await client.post("/api/blindspots/analyze")

    report = (await client.get("/api/blindspots")).json()
    assert len(report["profiles"]) == 1
    profile = report["profiles"][0]
    assert profile["status"] == "confirmed"
    assert profile["severity"] >= 2
    assert len(profile["evidence"]) >= 2


async def test_mri_cross_concept_clustering_pure():
    """跨概念聚类（纯函数）：同一缺口出现在多个主题 → cross_concept 模式。"""
    from models.quiz import QuizAttempt, QuizQuestion
    from services.mri import GappedAttempt, cluster_cross_concept

    classified = [
        GappedAttempt(
            QuizAttempt(question_id=1, topic=topic, user_answer="X", score=0.0),
            QuizQuestion(topic=topic, question="?", answer="A"),
            "boundary_blur",
            "分不清适用边界",
        )
        for topic in ("FastAPI", "LangGraph", "SQLAlchemy")
    ]
    clusters = cluster_cross_concept(classified)

    bb = next(c for c in clusters if c["gap_type"] == "boundary_blur")
    assert bb["cross_concept"] is True
    assert bb["topic_count"] == 3
    assert bb["evidence_count"] == 3
    assert set(bb["topics"]) == {"FastAPI", "LangGraph", "SQLAlchemy"}
    assert bb["topic_evidence_counts"] == {
        "FastAPI": 1,
        "LangGraph": 1,
        "SQLAlchemy": 1,
    }
    assert bb["severity"] == 3  # 证据数 ≥3


async def test_mri_cross_concept_clustering_endpoint(client):
    """跨主题答错 → analyze 落库 → 认知模式端点读出跨概念模式。"""
    for topic in ("FastAPI", "LangGraph", "SQLAlchemy"):
        await _make_wrong(client, topic)
    await client.post("/api/blindspots/analyze")

    body = (await client.get("/api/skills/cognitive-patterns")).json()
    patterns = body["patterns"]
    assert isinstance(patterns, list)
    assert len(patterns) >= 1
    # fallback 归到 mechanism_blackbox，且跨了 ≥2 个主题
    bb = next(p for p in patterns if p["gap_type"] == "mechanism_blackbox")
    assert bb["cross_concept"] is True
    assert len(bb["topics"]) >= 2
    assert bb["evidence_count"] >= 2


async def test_mri_cross_concept_clustering_empty(client):
    """没有盲区画像时，认知模式端点返回空列表。"""
    body = (await client.get("/api/skills/cognitive-patterns")).json()
    assert body["patterns"] == []
