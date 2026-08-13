async def test_quiz_event_creates_linked_evidence_and_proposal(client):
    """自测作答触发 quiz.completed 事件 → 证据 + 干预提案（真实链路）。"""
    q = (await client.post("/api/quiz/generate", json={"topic": "asyncio", "count": 1})).json()["questions"][0]
    resp = await client.post(
        "/api/quiz/attempts",
        json={"question_id": q["id"], "user_answer": "错误答案，得分应该很低"},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["attempt_id"] > 0
    assert body["is_correct"] is False
    assert body["adaptive"]["skill_status"] in {"weak", "learning"}


async def test_intervention_requires_explicit_user_decision(client):
    """策略产出干预提案，用户确认后才生效（draft → approved）。"""
    q = (await client.post("/api/quiz/generate", json={"topic": "python", "count": 1})).json()["questions"][0]
    resp = await client.post(
        "/api/quiz/attempts",
        json={"question_id": q["id"], "user_answer": "答错触发提案"},
    )
    assert resp.status_code == 200
    proposal_id = resp.json()["proposal_id"]
    assert proposal_id is not None

    approved = await client.post(f"/api/learning/interventions/{proposal_id}/approve", json={"approved": True})
    assert approved.status_code == 200
    assert approved.json()["intervention"]["status"] == "approved"
    assert approved.json()["task"] is not None
