"""Agent worker 单元测试：确定性成功路径 + LLM 路径 + 降级路径（超时/异常）。

worker 直接构造（llm_client=None 走确定性内核 / ScriptedLLM 走 LLM / SlowLLM 超时），
db_factory=AsyncSessionLocal（与 runner 一致，session-per-node）。
"""
from __future__ import annotations

from sqlalchemy import select

from core.database import AsyncSessionLocal
from models.blindspot import BlindspotProfile
from models.quiz import QuizAttempt, QuizQuestion
from models.target import LearningTarget
from services.agent.workers.registry import WORKERS
from tests.fakes import ScriptedLLM, SlowLLM

_SEED_ANSWER = "标准答案中的关键概念解释"


async def _seed_attempts(n: int = 3, user_answer: str = _SEED_ANSWER) -> None:
    async with AsyncSessionLocal() as db:
        for i in range(n):
            q = QuizQuestion(topic=f"t{i}", question=f"问题 {i}", answer="答案", explanation="")
            db.add(q)
            await db.flush()
            db.add(
                QuizAttempt(
                    question_id=q.id,
                    topic=f"t{i}",
                    user_answer=user_answer,
                    score=0.3,
                    is_correct=False,
                    evaluated_by="code",
                )
            )
        await db.commit()


# ── pattern_miner ──────────────────────────────────────────────

async def test_pattern_miner_deterministic(client, ):
    """无 LLM：全归 mechanism_blackbox，聚合 1 个画像。"""
    await _seed_attempts(3)
    worker = WORKERS["pattern_miner"](None, AsyncSessionLocal)
    result = await worker.run({})
    assert result["ok"] is True
    assert result["degraded"] is False
    assert result["output"]["count"] == 1

    async with AsyncSessionLocal() as db:
        profiles = (await db.execute(select(BlindspotProfile))).scalars().all()
        assert len(profiles) == 1
        assert profiles[0].pattern_type == "mechanism_blackbox"


async def test_pattern_miner_llm_path(client, ):
    """LLM 可用：按 prompt 返回 gap_type=factual_error → 画像按事实错误聚合。"""
    script = {
        "gap_type": '{"gap_type": "factual_error", "reason": "事实错误", "evidence": "证据"}'
    }
    await _seed_attempts(3)
    worker = WORKERS["pattern_miner"](ScriptedLLM(script), AsyncSessionLocal)
    result = await worker.run({})
    assert result["ok"] is True
    assert result["output"]["count"] == 1

    async with AsyncSessionLocal() as db:
        profiles = (await db.execute(select(BlindspotProfile))).scalars().all()
        assert len(profiles) == 1
        assert profiles[0].pattern_type == "factual_error"


# ── mastery_judge ──────────────────────────────────────────────

async def test_mastery_judge_no_llm_no_regrade(client, ):
    """无 LLM：grade 降级 code，不回写（regraded=0）。"""
    await _seed_attempts(3)
    worker = WORKERS["mastery_judge"](None, AsyncSessionLocal)
    result = await worker.run({})
    assert result["ok"] is True
    assert result["output"]["scanned"] == 3
    assert result["output"]["regraded"] == 0


async def test_mastery_judge_llm_regrades(client, ):
    """LLM 可用：弱作答重判为 llm，分数回写。"""
    script = {
        "得分点": (
            '{"score_points": [{"point": "概念正确", "quote": "标准答案中的关键概念解释",'
            ' "score": 1, "max": 1}], "feedback": "基本掌握"}'
        )
    }
    await _seed_attempts(3)
    worker = WORKERS["mastery_judge"](ScriptedLLM(script), AsyncSessionLocal)
    result = await worker.run({})
    assert result["ok"] is True
    assert result["output"]["regraded"] == 3

    async with AsyncSessionLocal() as db:
        attempts = (await db.execute(select(QuizAttempt))).scalars().all()
        assert len(attempts) == 3
        assert all(a.evaluated_by == "llm" for a in attempts)


# ── meta_coach ─────────────────────────────────────────────────

async def test_meta_coach_rule_based(client, ):
    """无 LLM：规则演化（空库也能产出 active 策略 v1）。"""
    worker = WORKERS["meta_coach"](None, AsyncSessionLocal)
    result = await worker.run({})
    assert result["ok"] is True
    assert result["output"]["status"] == "active"
    assert result["output"]["version"] >= 1


# ── planner ────────────────────────────────────────────────────

async def test_planner_deterministic_draft(client, ):
    """无 LLM：模板计划 → status=draft（供 plan_gate 审批）。"""
    async with AsyncSessionLocal() as db:
        target = LearningTarget(title="Python 基础", description="打基础", status="active")
        db.add(target)
        await db.commit()
        await db.refresh(target)
        target_id = target.id

    worker = WORKERS["planner"](None, AsyncSessionLocal)
    result = await worker.run({"target_id": target_id})
    assert result["ok"] is True
    assert result["output"]["status"] == "draft"
    assert result["output"]["plan_id"] > 0


# ── researcher ─────────────────────────────────────────────────

async def test_researcher_no_network(client, monkeypatch):
    """搜索被 mock：无 LLM 走模板方向，仍返回结构化 directions。"""
    async def fake_search(q, limit=5):
        return [{"title": "t", "url": "https://x.com"}]

    monkeypatch.setattr("services.research._web_search", fake_search)
    worker = WORKERS["researcher"](None, AsyncSessionLocal)
    result = await worker.run({"topic": "Python AI"})
    assert result["ok"] is True
    assert len(result["output"]["directions"]) >= 1


# ── vault ──────────────────────────────────────────────────────

async def test_vault_export_full(client, ):
    from models.skill import SkillTopic

    async with AsyncSessionLocal() as db:
        db.add(SkillTopic(name="Python", current_mastery=0.5, status="learning"))
        await db.commit()

    worker = WORKERS["vault"](None, AsyncSessionLocal)
    result = await worker.run({"tier": "full"})
    assert result["ok"] is True
    assert result["output"]["count"] > 0
    assert "vault" in result["output"]["vault_path"]


# ── stats ──────────────────────────────────────────────────────

async def test_stats_counts(client, ):
    await _seed_attempts(3)
    worker = WORKERS["stats"](None, AsyncSessionLocal)
    result = await worker.run({})
    assert result["ok"] is True
    assert result["output"]["quiz_attempts"] == 3
    assert result["output"]["accuracy"] is not None
    assert result["output"]["fsrs_cards_total"] == 0


# ── 降级路径 ──────────────────────────────────────────────────

async def test_worker_timeout_degraded(client, ):
    """LLM 慢于 timeout → 降级（ok=False, degraded=True），graph 仍可完成。"""
    await _seed_attempts(2)
    worker = WORKERS["pattern_miner"](SlowLLM(delay=5.0), AsyncSessionLocal)
    worker.timeout = 0.05
    result = await worker.run({})
    assert result["ok"] is False
    assert result["degraded"] is True
    assert "超时" in result["error"]


async def test_worker_exception_degraded(client, ):
    """_execute 抛异常 → 降级（不抛，不阻塞其他 worker）。"""
    worker = WORKERS["planner"](None, AsyncSessionLocal)
    result = await worker.run({})  # 无 target_id → ValueError
    assert result["ok"] is False
    assert result["degraded"] is True
    assert result["error"] is not None
