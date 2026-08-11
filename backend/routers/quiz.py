"""自测题（/api/quiz）：出题 → 判卷 → 自适应回灌 → 错题本。"""

from __future__ import annotations

import logging

from fastapi import APIRouter, Depends, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from core.database import get_db
from core.exceptions import NotFoundError
from models.provider import LLMProvider
from models.quiz import QuizAttempt, QuizQuestion
from schemas.quiz import QuizAttemptSubmit, QuizGenerate
from services.adaptive import apply_adaptive
from services.llm.client import LLMClient
from services.llm.usage import record_usage
from services.learning_loop import record_intervention_evidence, record_learning_event, record_quiz_evidence
from services.learning.projector import project_subject
from services.learning.runtime import propose_for_event
from services.quiz_generator import generate_questions
from services.quiz_grader import grade

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/quiz")


async def _get_llm_client(db: AsyncSession) -> LLMClient | None:
    result = await db.execute(select(LLMProvider).where(LLMProvider.is_active == True))  # noqa: E712
    provider = result.scalars().first()
    if provider is None:
        return None
    return LLMClient(base_url=provider.base_url, api_key=provider.api_key, model=provider.model)


@router.get("/next")
async def next_question(
    topic: str | None = None,
    db: AsyncSession = Depends(get_db),
):
    """取一道还没做过的题（可按 topic）。"""
    answered_ids = select(QuizAttempt.question_id)
    stmt = select(QuizQuestion).where(QuizQuestion.id.not_in(answered_ids))
    if topic:
        stmt = stmt.where(QuizQuestion.topic == topic)
    stmt = stmt.order_by(QuizQuestion.id).limit(1)
    result = await db.execute(stmt)
    q = result.scalars().first()
    if q is None:
        return {"question": None, "message": "没有待做的题目，可先为知识点生成题目"}
    return {"question": q.to_dict(include_answer=False)}


@router.post("/generate")
async def generate(body: QuizGenerate, db: AsyncSession = Depends(get_db)):
    """为知识点生成题目（LLM，无 key 时模板）。"""
    llm_client = await _get_llm_client(db)
    questions = await generate_questions(db, body.topic, body.count, llm_client)

    if llm_client is not None:
        try:
            await record_usage(db, feature="出题", provider="llm", model=llm_client.model, prompt_tokens=0, completion_tokens=0)
        except Exception:  # noqa: BLE001
            pass

    return {"questions": [q.to_dict(include_answer=False) for q in questions]}


@router.post("/attempts")
async def submit_attempt(body: QuizAttemptSubmit, request: Request, db: AsyncSession = Depends(get_db)):
    """提交答案 → 判卷 → 记录 attempt → 自适应回灌（掌握度/弱项/加密）。"""
    question = await db.get(QuizQuestion, body.question_id)
    if question is None:
        raise NotFoundError("题目不存在")
    actor = getattr(request.state, "actor", None)
    workspace_id = actor.workspace_id if actor else 1
    idempotency_key = request.headers.get("Idempotency-Key")
    if idempotency_key:
        existing = await db.scalar(select(QuizAttempt).where(QuizAttempt.idempotency_key == idempotency_key).limit(1))
        if existing is not None:
            return {"attempt_id": existing.id, "score": existing.score, "is_correct": existing.is_correct, "evaluated_by": existing.evaluated_by, "feedback": existing.judge_feedback, "score_points": [], "evidence_failures": [], "correct_answer": question.answer, "adaptive": None, "proposal_id": None}

    llm_client = await _get_llm_client(db)
    result = await grade(question, body.user_answer, llm_client)

    attempt = QuizAttempt(
        question_id=question.id,
        topic=question.topic,
        user_answer=body.user_answer,
        score=result.score,
        is_correct=result.score >= 0.8,
        evaluated_by=result.evaluated_by,
        judge_feedback=result.feedback,
        idempotency_key=idempotency_key,
    )
    db.add(attempt)
    await db.commit()
    await db.refresh(attempt)

    # 自适应回灌（排除本次答题，衰减基于之前的答题时间）
    adaptive = await apply_adaptive(
        db,
        topic=question.topic,
        score=result.score,
        source="quiz",
        question_id=question.id,
        exclude_attempt_id=attempt.id,
    )

    event = await record_learning_event(
        db,
        event_type="quiz.completed",
        source="quiz",
        subject=question.topic,
        payload={"attempt_id": attempt.id, "question_id": question.id, "score": result.score},
        workspace_id=workspace_id,
        idempotency_key=request.headers.get("Idempotency-Key"),
    )
    await record_quiz_evidence(
        db,
        event=event,
        topic=question.topic,
        score=result.score,
        attempt_id=attempt.id,
        question_id=question.id,
    )
    if adaptive:
        await record_intervention_evidence(
            db,
            event=event,
            subject=question.topic,
            intervention="adaptive learning policy applied",
            detail=adaptive if isinstance(adaptive, dict) else {},
        )
    await db.commit()

    await project_subject(db, workspace_id=workspace_id, subject=question.topic, event=event)
    proposal = await propose_for_event(db, event, workspace_id=workspace_id)
    await db.commit()

    # 答错 → 自动入 FSRS 复习队列（错题生成为复习卡片）
    if attempt.is_correct is False:
        try:
            from services.fsrs_service import create_card

            await create_card(
                db,
                topic=question.topic,
                question=question.question,
                answer=question.answer,
            )
        except Exception as e:  # noqa: BLE001
            logger.warning("错题入复习队列失败: %s", e)

    return {
        "attempt_id": attempt.id,
        "score": result.score,
        "is_correct": attempt.is_correct,
        "evaluated_by": result.evaluated_by,
        "feedback": result.feedback,
        "score_points": result.score_points,
        "evidence_failures": result.evidence_failures,
        "correct_answer": question.answer,
        "adaptive": adaptive,
        "proposal_id": proposal.id if proposal else None,
    }


@router.get("/wrong-bank")
async def wrong_bank(db: AsyncSession = Depends(get_db)):
    """错题本：答错的题 + 最近一次作答。"""
    stmt = (
        select(QuizQuestion, QuizAttempt)
        .join(QuizAttempt, QuizAttempt.question_id == QuizQuestion.id)
        .where(QuizAttempt.is_correct == False)  # noqa: E712
        .order_by(QuizAttempt.id.desc())
    )
    result = await db.execute(stmt)
    items = []
    seen: set[int] = set()
    for q, a in result.all():
        if q.id in seen:
            continue
        seen.add(q.id)
        items.append(
            {
                "question": q.to_dict(include_answer=True),
                "attempt": {
                    "id": a.id,
                    "user_answer": a.user_answer,
                    "score": a.score,
                    "feedback": a.judge_feedback,
                },
            }
        )
    return {"items": items}
