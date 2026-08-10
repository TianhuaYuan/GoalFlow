"""Idempotent demo data for product walkthroughs.

Commands (from the repository root):
``backend/.venv/Scripts/python.exe backend/scripts/seed_demo.py seed``
``backend/.venv/Scripts/python.exe backend/scripts/seed_demo.py clear``
Only rows carrying ``DEMO_PREFIX`` are ever removed.
"""

from __future__ import annotations

import asyncio
import hashlib
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

from sqlalchemy import delete, select

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import models  # noqa: F401
from core.database import AsyncSessionLocal, Base, engine
from core.migrations import ensure_schema
from models.blindspot import BlindspotProfile
from models.conversation import Conversation, ConversationAttachment, Message
from models.fsrs import FsrsCard, RevisionQueue
from models.incentive import FocusSession
from models.intervention import InterventionProposal
from models.learning_event import LearningEvidence, LearningEvent
from models.material import Material
from models.policy import CoachPolicy
from models.profile import Profile
from models.quiz import QuizAttempt, QuizQuestion
from models.skill import SkillGraphEdge, SkillTopic
from models.target import LearningPlan, LearningTarget, LearningTask, PlanStage
from models.usage_record import UsageRecord
from services.learning_loop import record_learning_event, record_quiz_evidence

DEMO_PREFIX = "[demo:cortex-v1]"


async def _prepare() -> None:
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
        await ensure_schema(conn)


async def seed_demo() -> dict[str, int]:
    await _prepare()
    async with AsyncSessionLocal() as db:
        existing = await db.scalar(select(LearningTarget.id).where(LearningTarget.title.startswith(DEMO_PREFIX)).limit(1))
        if existing is not None:
            return {"created": 0, "targets": 0, "tasks": 0, "cards": 0, "materials": 0, "conversations": 0}

        today = date.today()
        target = LearningTarget(
            title=f"{DEMO_PREFIX} Python AI Agent 应用开发秋招",
            description="演示场景：把 Python、RAG、LangGraph 和 MCP 组合成可展示作品。",
            is_active=False,
            deadline=today + timedelta(days=84),
            acceptance_criteria="完成 3 个端到端案例并能解释证据、评估与部署边界。",
        )
        plan = LearningPlan(target_id=0, title=f"{DEMO_PREFIX} Agent 工程路线", description="FastAPI 异步、RAG、LangGraph 三阶段。", status="active")
        db.add(target)
        await db.flush()
        plan.target_id = target.id
        db.add(plan)
        await db.flush()

        stages = [
            PlanStage(plan_id=plan.id, title=f"{DEMO_PREFIX} FastAPI 异步", description="建立可靠 Web 基础。", order_index=1, duration_days=14, status="done"),
            PlanStage(plan_id=plan.id, title=f"{DEMO_PREFIX} RAG 评估", description="理解召回、引用和失败样例。", order_index=2, duration_days=21, status="doing"),
            PlanStage(plan_id=plan.id, title=f"{DEMO_PREFIX} LangGraph 编排", description="实现状态、恢复和人工确认。", order_index=3, duration_days=28, status="todo"),
        ]
        db.add_all(stages)
        await db.flush()

        task_specs = [
            ("完成 async/await 取消传播笔记", -3, "done"), ("写一个 FastAPI streaming endpoint", -2, "done"),
            ("比较 BM25 与向量召回", -1, "todo"), ("记录一个 RAG 失败样例", 0, "doing"),
            ("为引用支持度定义验收指标", 0, "todo"), ("实现检索评估脚本", 1, "todo"),
            ("理解 LangGraph checkpoint", 2, "todo"), ("设计人工确认 gate", 3, "todo"),
            ("写一个可重放事件", 4, "todo"), ("整理作品集 README", 5, "todo"),
        ]
        tasks = [
            LearningTask(
                plan_id=plan.id, stage_id=stages[index // 4].id,
                title=f"{DEMO_PREFIX} {title}", description="演示任务：完成后记录证据并决定下一步。",
                task_type="learn" if index % 3 else "quiz", scheduled_date=today + timedelta(days=offset),
                status=status, importance=3 if index < 5 else 2,
                completed_at=datetime.now() - timedelta(days=1) if status == "done" else None,
            )
            for index, (title, offset, status) in enumerate(task_specs)
        ]
        db.add_all(tasks)

        topics = ["FastAPI", "asyncio", "RAG", "LangGraph", "MCP"]
        db.add_all([
            SkillTopic(plan_id=plan.id, name=f"{DEMO_PREFIX} {name}", description=f"{name} 核心能力与工程边界。", current_mastery=value, status="weak" if value < 0.5 else "learning", adjust_reason="demo evidence")
            for name, value in zip(topics, [0.72, 0.61, 0.38, 0.44, 0.29])
        ])
        db.add_all([
            SkillGraphEdge(source=f"{DEMO_PREFIX} FastAPI", target=f"{DEMO_PREFIX} asyncio", relation="prerequisite"),
            SkillGraphEdge(source=f"{DEMO_PREFIX} asyncio", target=f"{DEMO_PREFIX} RAG", relation="related"),
            SkillGraphEdge(source=f"{DEMO_PREFIX} RAG", target=f"{DEMO_PREFIX} LangGraph", relation="prerequisite"),
        ])

        questions: list[QuizQuestion] = []
        for index, topic in enumerate(topics):
            question = QuizQuestion(
                topic=f"{DEMO_PREFIX} {topic}", question=f"{DEMO_PREFIX} 如何验证 {topic} 的一个关键工程假设？",
                options=["只看模型输出", "定义可重复验收指标", "增加更多 Agent", "跳过失败样例"],
                answer="定义可重复验收指标", explanation="可复现的指标和失败样例才能支持迭代。", difficulty=min(5, index + 1),
            )
            questions.append(question)
        db.add_all(questions)
        await db.flush()
        db.add_all([
            QuizAttempt(question_id=q.id, topic=q.topic, user_answer="定义可重复验收指标", score=0.9 if index < 2 else 0.45, is_correct=index < 2, evaluated_by="demo", judge_feedback="演示答题记录。")
            for index, q in enumerate(questions)
        ])

        cards: list[FsrsCard] = []
        for index, topic in enumerate(topics + ["Python", "Docker", "事件驱动"]):
            card = FsrsCard(topic=f"{DEMO_PREFIX} {topic}", question=f"{DEMO_PREFIX} 解释 {topic} 的一个边界。", answer="用证据和可验证行为说明边界。", due_date=datetime.now() + timedelta(days=0 if index < 3 else index), state=2)
            cards.append(card)
        db.add_all(cards)
        await db.flush()
        db.add_all([RevisionQueue(card_id=card.id, due_at=card.due_date, done=False) for card in cards[:3]])

        material_bodies = [
            ("Markdown", "# Demo RAG\n\n引用支持度必须能回到原文位置。"),
            ("TXT", "Demo asyncio notes: cancellation is part of the contract."),
            ("Generated", "事件驱动学习闭环：事件、证据、状态、策略、干预。"),
        ]
        materials = []
        for label, content in material_bodies:
            materials.append(Material(content_hash=hashlib.sha256((DEMO_PREFIX + content).encode()).hexdigest(), title=f"{DEMO_PREFIX} {label} 资料", content=content, source="generated" if label == "Generated" else "imported", topic=f"{DEMO_PREFIX} RAG"))
        db.add_all(materials)

        conversations = []
        for index in range(3):
            conversation = Conversation(title=f"{DEMO_PREFIX} 第 {index + 1} 次学习复盘")
            conversations.append(conversation)
            db.add(conversation)
            await db.flush()
            db.add_all([
                Message(conversation_id=conversation.id, role="user", content=f"{DEMO_PREFIX} 我在复盘第 {index + 1} 个问题。"),
                Message(conversation_id=conversation.id, role="assistant", content="先记录证据，再选择下一步干预。"),
            ])

        db.add_all([
            BlindspotProfile(title=f"{DEMO_PREFIX} 把组件数量当作架构质量", pattern_type="abstraction", description="倾向先增加 Agent，再定义状态与验收。", evidence=[{"topic": "RAG", "reason": "演示证据 1"}, {"topic": "LangGraph", "reason": "演示证据 2"}, {"topic": "MCP", "reason": "演示证据 3"}], severity=2, status="open"),
            BlindspotProfile(title=f"{DEMO_PREFIX} 把召回命中当作回答可靠", pattern_type="evidence", description="需要同时检查引用支持度和覆盖度。", evidence=[{"topic": "RAG", "reason": "演示证据 1"}, {"topic": "RAG", "reason": "演示证据 2"}, {"topic": "RAG", "reason": "演示证据 3"}], severity=2, status="open"),
        ])
        db.add(CoachPolicy(name=f"{DEMO_PREFIX} evidence_first", version=1, status="active", content={"min_evidence": 2}, rationale="演示策略：证据先于复杂 Agent。"))
        if await db.scalar(select(Profile.id).limit(1)) is None:
            db.add(Profile(nickname=f"{DEMO_PREFIX} 演示学习者", background="演示数据，不代表真实画像。", goal="理解 AI Agent 工程化边界。", onboarding_done=True))
        db.add_all([FocusSession(duration_seconds=25 * 60, source="demo", created_at=datetime.now() - timedelta(days=index)) for index in range(7)])
        db.add_all([UsageRecord(feature=f"{DEMO_PREFIX} chat", provider="demo", model="demo", prompt_tokens=100 + index, completion_tokens=50, request_id=f"{DEMO_PREFIX}-{index}", created_at=datetime.now() - timedelta(days=index)) for index in range(7)])

        await db.flush()
        event = await record_learning_event(db, event_type="quiz.completed", source="demo_seed", subject=f"{DEMO_PREFIX} RAG", payload={"topic": f"{DEMO_PREFIX} RAG", "score": 0.45})
        await record_quiz_evidence(db, event=event, topic=f"{DEMO_PREFIX} RAG", score=0.45, attempt_id=1, question_id=questions[2].id)
        await db.commit()
        return {"created": 1, "targets": 1, "tasks": len(tasks), "cards": len(cards), "materials": len(materials), "conversations": len(conversations)}


async def clear_demo() -> dict[str, int]:
    await _prepare()
    async with AsyncSessionLocal() as db:
        target_ids = select(LearningTarget.id).where(LearningTarget.title.startswith(DEMO_PREFIX))
        plan_ids = select(LearningPlan.id).where(LearningPlan.title.startswith(DEMO_PREFIX))
        stage_ids = select(PlanStage.id).where(PlanStage.title.startswith(DEMO_PREFIX))
        conversation_ids = select(Conversation.id).where(Conversation.title.startswith(DEMO_PREFIX))
        material_ids = select(Material.id).where(Material.title.startswith(DEMO_PREFIX))
        card_ids = select(FsrsCard.id).where(FsrsCard.topic.startswith(DEMO_PREFIX))
        question_ids = select(QuizQuestion.id).where(QuizQuestion.topic.startswith(DEMO_PREFIX))
        event_ids = select(LearningEvent.event_id).where(LearningEvent.source == "demo_seed")
        counts = {
            "targets": await db.scalar(select(LearningTarget.id).where(LearningTarget.title.startswith(DEMO_PREFIX)).limit(1)) or 0,
        }
        await db.execute(delete(InterventionProposal).where(InterventionProposal.event_id.in_(event_ids)))
        await db.execute(delete(LearningEvidence).where(LearningEvidence.event_id.in_(event_ids)))
        await db.execute(delete(LearningEvent).where(LearningEvent.source == "demo_seed"))
        await db.execute(delete(RevisionQueue).where(RevisionQueue.card_id.in_(card_ids)))
        await db.execute(delete(FsrsCard).where(FsrsCard.topic.startswith(DEMO_PREFIX)))
        await db.execute(delete(QuizAttempt).where(QuizAttempt.question_id.in_(question_ids)))
        await db.execute(delete(QuizQuestion).where(QuizQuestion.topic.startswith(DEMO_PREFIX)))
        await db.execute(delete(Message).where(Message.conversation_id.in_(conversation_ids)))
        await db.execute(delete(ConversationAttachment).where(ConversationAttachment.conversation_id.in_(conversation_ids)))
        await db.execute(delete(Conversation).where(Conversation.title.startswith(DEMO_PREFIX)))
        await db.execute(delete(Material).where(Material.title.startswith(DEMO_PREFIX)))
        await db.execute(delete(BlindspotProfile).where(BlindspotProfile.title.startswith(DEMO_PREFIX)))
        await db.execute(delete(CoachPolicy).where(CoachPolicy.name.startswith(DEMO_PREFIX)))
        await db.execute(delete(UsageRecord).where(UsageRecord.feature.startswith(DEMO_PREFIX)))
        await db.execute(delete(FocusSession).where(FocusSession.source == "demo"))
        await db.execute(delete(SkillGraphEdge).where(SkillGraphEdge.source.startswith(DEMO_PREFIX)))
        await db.execute(delete(SkillTopic).where(SkillTopic.name.startswith(DEMO_PREFIX)))
        await db.execute(delete(LearningTask).where(LearningTask.title.startswith(DEMO_PREFIX)))
        await db.execute(delete(PlanStage).where(PlanStage.title.startswith(DEMO_PREFIX)))
        await db.execute(delete(LearningPlan).where(LearningPlan.title.startswith(DEMO_PREFIX)))
        await db.execute(delete(LearningTarget).where(LearningTarget.title.startswith(DEMO_PREFIX)))
        await db.execute(delete(Profile).where(Profile.nickname.startswith(DEMO_PREFIX)))
        await db.commit()
        counts["cleared"] = 1
        return counts


async def main(command: str) -> None:
    result = await seed_demo() if command == "seed" else await clear_demo() if command == "clear" else None
    if result is None:
        raise SystemExit("usage: seed_demo.py seed|clear")
    print(result)


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1] if len(sys.argv) > 1 else "seed"))
