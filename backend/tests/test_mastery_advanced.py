"""掌握度深化测试：0.95 门控 mastered + 时间衰减。"""

from __future__ import annotations

from datetime import datetime, timedelta

from sqlalchemy import select


async def test_mastered_gate(client):
    """连续答对 → 掌握度达 0.95 门控 → status=mastered。"""
    gen = (await client.post("/api/quiz/generate", json={"topic": "Pydantic", "count": 2})).json()["questions"]
    choice = next(q for q in gen if q["options"])

    # 连续答对多题把掌握度推到 0.95
    for _ in range(8):
        await client.post("/api/quiz/attempts", json={"question_id": choice["id"], "user_answer": "B"})

    mastery = (await client.get("/api/mastery")).json()
    topic = next(t for t in mastery["topics"] if t["name"] == "Pydantic")
    assert topic["current_mastery"] >= 0.95
    assert topic["status"] == "mastered"


async def test_mastery_time_decay(client, app_data_dir):
    """距上次答题超过 7 天 → 掌握度衰减。"""
    from core.database import AsyncSessionLocal
    from models.quiz import QuizAttempt

    gen = (await client.post("/api/quiz/generate", json={"topic": "FastAPI", "count": 2})).json()["questions"]
    choice = next(q for q in gen if q["options"])
    # 答对两次，建立掌握度
    for _ in range(2):
        await client.post("/api/quiz/attempts", json={"question_id": choice["id"], "user_answer": "B"})

    mastery_before = (await client.get("/api/mastery")).json()["topics"]
    before = next(t for t in mastery_before if t["name"] == "FastAPI")["current_mastery"]

    # 把上次答题时间改到 10 天前
    async with AsyncSessionLocal() as db:
        attempts = (
            await db.execute(select(QuizAttempt).where(QuizAttempt.topic == "FastAPI"))
        ).scalars().all()
        for a in attempts:
            a.created_at = datetime.now() - timedelta(days=10)
        await db.commit()

    # 再做一题触发衰减
    await client.post("/api/quiz/attempts", json={"question_id": choice["id"], "user_answer": "B"})

    mastery_after = (await client.get("/api/mastery")).json()["topics"]
    after = next(t for t in mastery_after if t["name"] == "FastAPI")["current_mastery"]
    # 衰减 10% 后再 +0.15，应小于无衰减的预期
    assert after < before + 0.15
