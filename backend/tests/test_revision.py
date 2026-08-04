"""M6：FSRS 复习队列 + 人类在环审批 + 费曼讲回去。"""

from __future__ import annotations


async def test_wrong_answer_creates_review_card(client):
    """答错 → 自动生成 FSRS 复习卡片并进入待复习队列。"""
    gen = (await client.post("/api/quiz/generate", json={"topic": "FastAPI", "count": 2})).json()["questions"]
    choice = next(q for q in gen if q["options"])
    await client.post("/api/quiz/attempts", json={"question_id": choice["id"], "user_answer": "Z"})

    due = (await client.get("/api/revision/due")).json()["cards"]
    assert len(due) >= 1
    assert due[0]["topic"] == "FastAPI"
    assert due[0]["question"]


async def test_review_updates_fsrs_schedule(client):
    """复习打分（Good）→ FSRS 更新调度（due 延后、stability 变化）。"""
    gen = (await client.post("/api/quiz/generate", json={"topic": "Pydantic", "count": 2})).json()["questions"]
    choice = next(q for q in gen if q["options"])
    await client.post("/api/quiz/attempts", json={"question_id": choice["id"], "user_answer": "Z"})

    card_id = (await client.get("/api/revision/due")).json()["cards"][0]["id"]
    before = (await client.get("/api/revision/due")).json()["cards"][0]
    resp = await client.post(f"/api/revision/{card_id}/review", json={"rating": 3})  # Good
    assert resp.status_code == 200
    body = resp.json()
    card = body["card"]
    assert card["id"] == card_id
    # Good → due 延后（未来）、stability 增加
    assert card["due_date"] > before["due_date"]
    assert card["stability"] > before["stability"]
    # 掌握度联动：Good → mastery 提升
    assert body["adaptive"]["mastery_after"] > 0


async def test_review_again_keeps_due_soon(client):
    """Again（忘记）→ due 仍很近（立即复习）。"""
    gen = (await client.post("/api/quiz/generate", json={"topic": "SQLAlchemy", "count": 2})).json()["questions"]
    choice = next(q for q in gen if q["options"])
    await client.post("/api/quiz/attempts", json={"question_id": choice["id"], "user_answer": "Z"})

    card_id = (await client.get("/api/revision/due")).json()["cards"][0]["id"]
    resp = await client.post(f"/api/revision/{card_id}/review", json={"rating": 1})  # Again
    card = resp.json()["card"]
    # Again → 卡片仍到期（due 在最近/已过）
    import datetime
    from datetime import timezone as tz
    due = datetime.datetime.fromisoformat(card["due_date"])
    now = datetime.datetime.now(tz.utc).replace(tzinfo=None)
    assert due <= now + datetime.timedelta(minutes=1)


async def test_feynman_evaluate_fallback(client):
    """无 LLM 时费曼评估走中性 fallback，仍返回评估结果。"""
    resp = await client.post(
        "/api/feynman/evaluate",
        json={"topic": "FastAPI", "explanation": "FastAPI 是 Python 的 web 框架，支持异步。"},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["score"] == 0.5
    assert body["evaluated_by"] == "code"


async def test_feynman_evaluate_with_llm(client, monkeypatch):
    """有 LLM 时费曼评估走证据化评分，掌握度联动。"""
    from tests.fakes import FakeLLMClient
    import routers.feynman as feynman_router

    eval_json = (
        '{"score_points": [{"point": "准确定义", "quote": "web 框架", "score": 1, "max": 1},'
        '{"point": "机制解释", "quote": "支持异步", "score": 1, "max": 1}],'
        '"gap_types": ["boundary_blur"], "feedback": "理解较好"}'
    )

    async def fake_chat(self, messages, temperature=0.3):
        from services.llm.client import LLMUsage
        return eval_json, LLMUsage(prompt_tokens=30, completion_tokens=20)

    monkeypatch.setattr(FakeLLMClient, "chat", fake_chat)
    monkeypatch.setattr(feynman_router, "LLMClient", FakeLLMClient)

    await client.post(
        "/api/llm/providers",
        json={"name": "Fake", "provider_type": "ollama", "model": "m", "is_active": True},
    )
    resp = await client.post(
        "/api/feynman/evaluate",
        json={"topic": "FastAPI", "explanation": "FastAPI 是 Python 的 web 框架，支持异步。"},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["score"] == 1.0  # 2/2 得分点
    assert "boundary_blur" in body["gap_types"]
    assert body["adaptive"]["mastery_after"] > 0

    # 盲区画像已关联
    profiles = (await client.get("/api/blindspots")).json()["profiles"]
    assert any(p["pattern_type"] == "boundary_blur" for p in profiles)


async def test_plan_requires_approval(client):
    """人类在环：生成计划为 draft，审批后才 active。"""
    target_id = (await client.post("/api/targets", json={"title": "学 FastAPI", "description": "x", "is_active": True})).json()["id"]
    plan = (await client.post("/api/plans/generate", json={"target_id": target_id})).json()["plan"]
    assert plan["status"] == "draft"

    listing = (await client.get("/api/plans")).json()["plans"]
    assert listing[0]["status"] == "draft"

    resp = await client.post(f"/api/plans/{plan['id']}/approve")
    assert resp.status_code == 200
    assert resp.json()["status"] == "active"

    listing = (await client.get("/api/plans")).json()["plans"]
    assert listing[0]["status"] == "active"
