"""M8：Meta-Coach 进化（策略→反馈→新版本）+ 每日/周复盘 + 随手记。"""

from __future__ import annotations


async def test_rule_based_evolution(client):
    """数据驱动演化：答对率低 → 新版本策略产生，旧版本归档。"""
    # 制造低答对率：答错多题
    for i in range(3):
        gen = (await client.post("/api/quiz/generate", json={"topic": f"Topic{i}", "count": 2})).json()["questions"]
        choice = next(q for q in gen if q["options"])
        await client.post("/api/quiz/attempts", json={"question_id": choice["id"], "user_answer": "Z"})

    resp = await client.post("/api/policies/evolve")
    assert resp.status_code == 200
    policy = resp.json()["policy"]
    assert policy["status"] == "active"
    assert policy["version"] >= 1
    assert "task_volume_per_day" in policy["content"]

    # 再次演化 → 新版本出现
    resp2 = await client.post("/api/policies/evolve")
    assert resp2.json()["policy"]["version"] == policy["version"] + 1

    # 版本列表
    listing = (await client.get("/api/policies")).json()["policies"]
    assert len(listing) >= 2
    # 旧版本已归档
    assert listing[-1]["status"] == "archived"


async def test_reflexion_llm_loop(client):
    """Reflexion 三阶段：LLM 出草稿 → 自我批判 → 修正版才被采纳。

    验证：批判修正后的 suggested_policy（strengthen_multiplier=2）覆盖草稿，
    且确定性钳制生效（越界参数被 _clamp_policy 拉回）。
    """
    from core.database import AsyncSessionLocal
    from services.meta_coach import evolve_policy
    from tests.fakes import ScriptedLLM

    # 顺序关键：phase1 无 "critique" 命中 "suggested_policy"（草稿）；
    # phase2 有 "critique" 命中修正版。两轮循环共 4 次 chat，命中同一 script。
    llm = ScriptedLLM(
        script={
            '"critique"': (
                '{"critique": "弱项多却未加强加密", '
                '"rationale": "修正：加强弱项", '
                '"suggested_policy": {"task_volume_per_day": 999, "review_frequency": 2, '
                '"strengthen_multiplier": 2, "quiz_per_week": 3}}'
            ),
            '"suggested_policy"': (
                '{"rationale": "草稿", '
                '"suggested_policy": {"task_volume_per_day": 3, "review_frequency": 2, '
                '"strengthen_multiplier": 1, "quiz_per_week": 3}}'
            ),
        }
    )
    async with AsyncSessionLocal() as db:
        policy = await evolve_policy(db, llm_client=llm)
    # 修正版被采纳（不是草稿：strengthen_multiplier 1 → 2）
    assert policy.content["strengthen_multiplier"] == 2
    # 修正版越界值被确定性钳制（999 → 6）
    assert policy.content["task_volume_per_day"] == 6
    # learner_profile additive 字段保留
    assert "learner_profile" in policy.content


async def test_weekly_report_triggers_evolution(client):
    """周报触发策略演化。"""
    resp = await client.get("/api/reports/weekly")
    assert resp.status_code == 200
    body = resp.json()
    assert "policy_evolved" in body
    assert body["policy_evolved"]["version"] >= 1


async def test_daily_report(client):
    """每日复盘结构完整。"""
    resp = await client.get("/api/reports/daily")
    assert resp.status_code == 200
    body = resp.json()
    assert "tasks_done" in body
    assert "suggestions" in body
    assert isinstance(body["suggestions"], list)


async def test_policy_rollback(client):
    """回滚：指定版本激活，其余归档。"""
    await client.post("/api/policies/evolve")
    await client.post("/api/policies/evolve")
    policies = (await client.get("/api/policies")).json()["policies"]
    v1 = next(p for p in policies if p["version"] == 1)

    resp = await client.post(f"/api/policies/{v1['id']}/rollback")
    assert resp.status_code == 200
    assert resp.json()["policy"]["status"] == "active"

    active = (await client.get("/api/policies/active")).json()["policy"]
    assert active["version"] == 1


async def test_quick_note(client):
    """随手记 → 进知识库 + 可检索。"""
    resp = await client.post("/api/notes", json={"content": "今天学到：代理模式解耦主流程与具体实现"})
    assert resp.status_code == 200
    assert resp.json()["deduplicated"] is False

    listing = (await client.get("/api/notes")).json()["notes"]
    assert len(listing) == 1
    assert listing[0]["topic"] == "随手记"
