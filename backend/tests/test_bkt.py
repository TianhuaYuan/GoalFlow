"""BKT（贝叶斯知识追踪）掌握度更新测试：BKTUpdate 纯函数 + apply_adaptive 集成。

BKTUpdate 移植自 tutor-mcp algorithms/bkt.go（来源标注见 services/bkt.py 模块 docstring）。
集成部分沿用 API 客户端夹具（模板选择题答案为 B，选 B 对、选 A 错）。
"""

from __future__ import annotations

import math

from services.bkt import (
    BKTUpdate,
    DEFAULT_P_FORGET,
    DEFAULT_P_GUESS,
    DEFAULT_P_LEARN,
    DEFAULT_P_SLIP,
    MIN_PRIOR,
)

# --- BKTUpdate 纯函数 ---


def test_bkt_correct_increases_mastery():
    """答对 → 掌握度后验上升。"""
    assert BKTUpdate(0.5, True) > 0.5


def test_bkt_wrong_decreases_mastery():
    """答错 → 掌握度后验下降。"""
    assert BKTUpdate(0.5, False) < 0.5


def test_bkt_converges_above_095_on_repeat_correct():
    """连对收敛：多次答对后掌握度 >= 0.95（可过 0.95 门控）。"""
    m = MIN_PRIOR
    for _ in range(20):
        m = BKTUpdate(m, True)
    assert m >= 0.95


def test_bkt_epsilon_guards_nan_correct_branch():
    """退化输入（mastery=0 ∧ slip=0 ∧ guess=0）答对 → 防 NaN，结果在 [0,1]。"""
    result = BKTUpdate(0.0, True, p_learn=0.0, p_forget=0.0, p_slip=0.0, p_guess=0.0)
    assert not math.isnan(result)
    assert 0.0 <= result <= 1.0


def test_bkt_epsilon_guards_nan_wrong_branch():
    """退化输入（mastery=1 ∧ slip=0 ∧ guess=1）答错 → 防 NaN，结果在 [0,1]。"""
    result = BKTUpdate(1.0, False, p_learn=0.0, p_forget=0.0, p_slip=0.0, p_guess=1.0)
    assert not math.isnan(result)
    assert 0.0 <= result <= 1.0


def test_bkt_clamps_to_bounds():
    """clamp 边界：极端输入反复更新不越界 [0,1]。"""
    m = 0.99
    for _ in range(10):
        m = BKTUpdate(m, True)
    assert m <= 1.0

    m = 0.01
    for _ in range(10):
        m = BKTUpdate(m, False)
    assert m >= 0.0


# --- apply_adaptive 集成（走 API 客户端，真实判卷 → 自适应回灌） ---


async def test_adaptive_correct_raises_mastery(client):
    """集成：答对 → 掌握度上升。"""
    gen = (await client.post("/api/quiz/generate", json={"topic": "FastAPI", "count": 2})).json()["questions"]
    choice = next(q for q in gen if q["options"])  # 模板选择题答案 B
    resp = await client.post("/api/quiz/attempts", json={"question_id": choice["id"], "user_answer": "B"})
    assert resp.status_code == 200
    adaptive = resp.json()["adaptive"]
    assert adaptive["mastery_after"] > adaptive["mastery_before"]


async def test_adaptive_wrong_lowers_mastery(client):
    """集成：建立掌握度后答错 → 掌握度下降。"""
    gen = (await client.post("/api/quiz/generate", json={"topic": "Pydantic", "count": 2})).json()["questions"]
    choice = next(q for q in gen if q["options"])
    # 先答对两次建立掌握度（约 0.78）
    for _ in range(2):
        await client.post("/api/quiz/attempts", json={"question_id": choice["id"], "user_answer": "B"})
    # 再答错 → BKT 后验下降
    resp = await client.post("/api/quiz/attempts", json={"question_id": choice["id"], "user_answer": "A"})
    adaptive = resp.json()["adaptive"]
    assert adaptive["mastery_after"] < adaptive["mastery_before"]


async def test_adaptive_persists_bkt_params(client):
    """集成：apply_adaptive 把 BKT 参数持久化到 skill_topics.p_* 列。"""
    from sqlalchemy import select

    from core.database import AsyncSessionLocal
    from models.skill import SkillTopic

    gen = (await client.post("/api/quiz/generate", json={"topic": "SQLAlchemy", "count": 2})).json()["questions"]
    choice = next(q for q in gen if q["options"])
    await client.post("/api/quiz/attempts", json={"question_id": choice["id"], "user_answer": "B"})

    async with AsyncSessionLocal() as db:
        skill = (await db.execute(select(SkillTopic).where(SkillTopic.name == "SQLAlchemy"))).scalars().first()
        assert skill is not None
        assert skill.p_learn == DEFAULT_P_LEARN
        assert skill.p_forget == DEFAULT_P_FORGET
        assert skill.p_slip == DEFAULT_P_SLIP
        assert skill.p_guess == DEFAULT_P_GUESS


async def test_adaptive_mastered_gate(client):
    """集成：连对收敛后掌握度 >= 0.95 → 0.95 门控 status=mastered。"""
    gen = (await client.post("/api/quiz/generate", json={"topic": "Pydantic", "count": 2})).json()["questions"]
    choice = next(q for q in gen if q["options"])
    for _ in range(10):
        resp = await client.post("/api/quiz/attempts", json={"question_id": choice["id"], "user_answer": "B"})
    assert resp.json()["adaptive"]["mastery_after"] >= 0.95
    assert resp.json()["adaptive"]["skill_status"] == "mastered"
