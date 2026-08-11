from __future__ import annotations

from datetime import datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from core.exceptions import AppError, NotFoundError
from models.assessment import AssessmentAttempt, AssessmentSession, QuestionPresentation
from models.learning_event import LearningEvidence
from models.quiz import QuizQuestion
from services.learning.event_bus import create_and_publish
from services.learning.projector import project_subject
from services.learning.runtime import propose_for_event
from services.quiz_grader import grade


class AssessmentRuntime:
    def __init__(self, db: AsyncSession, workspace_id: int = 1):
        self.db = db
        self.workspace_id = workspace_id

    async def create_session(self, subject: str, mode: str = "quiz") -> AssessmentSession:
        session = AssessmentSession(workspace_id=self.workspace_id, subject=subject, mode=mode)
        self.db.add(session)
        await self.db.commit()
        await self.db.refresh(session)
        return session

    async def present_question(self, session_id: int) -> tuple[AssessmentSession, QuestionPresentation, QuizQuestion]:
        session = await self.db.scalar(
            select(AssessmentSession).where(
                AssessmentSession.id == session_id,
                AssessmentSession.workspace_id == self.workspace_id,
            )
        )
        if session is None:
            raise NotFoundError("assessment session not found")
        if session.status != "active":
            raise AppError("assessment session is not active", status_code=409, error_code="assessment_not_active")
        presented = select(QuestionPresentation.question_id).where(QuestionPresentation.session_id == session_id)
        question = await self.db.scalar(
            select(QuizQuestion)
            .where(QuizQuestion.workspace_id == self.workspace_id, QuizQuestion.topic == session.subject, QuizQuestion.id.not_in(presented))
            .order_by(QuizQuestion.difficulty, QuizQuestion.id)
            .limit(1)
        )
        if question is None:
            question = await self.db.scalar(
                select(QuizQuestion).where(QuizQuestion.workspace_id == self.workspace_id).order_by(QuizQuestion.id).limit(1)
            )
        if question is None:
            raise AppError("no question available for this subject", status_code=404, error_code="question_unavailable")
        sequence = int((await self.db.scalar(select(QuestionPresentation.id).where(QuestionPresentation.session_id == session_id))) or 0)
        presentation = QuestionPresentation(
            workspace_id=self.workspace_id,
            session_id=session_id,
            question_id=question.id,
            sequence=sequence + 1,
        )
        self.db.add(presentation)
        await self.db.commit()
        await self.db.refresh(presentation)
        return session, presentation, question

    async def submit_answer(self, session_id: int, presentation_id: int, user_answer: str) -> dict:
        presentation = await self.db.scalar(
            select(QuestionPresentation).where(
                QuestionPresentation.id == presentation_id,
                QuestionPresentation.session_id == session_id,
                QuestionPresentation.workspace_id == self.workspace_id,
            )
        )
        if presentation is None:
            raise NotFoundError("question presentation not found")
        existing = await self.db.scalar(select(AssessmentAttempt).where(AssessmentAttempt.presentation_id == presentation.id).limit(1))
        if existing is not None:
            return self._attempt_view(existing)
        question = await self.db.get(QuizQuestion, presentation.question_id)
        if question is None:
            raise NotFoundError("question not found")
        result = await grade(question, user_answer, None)
        attempt = AssessmentAttempt(
            workspace_id=self.workspace_id,
            session_id=session_id,
            presentation_id=presentation.id,
            user_answer=user_answer,
            score=result.score,
            evaluator=result.evaluated_by,
            feedback=result.feedback,
            evidence={
                "question_id": question.id,
                "rubric": result.score_points,
                "failures": result.evidence_failures,
            },
        )
        self.db.add(attempt)
        presentation.status = "submitted"
        presentation.submitted_at = datetime.utcnow()
        event = await create_and_publish(
            self.db,
            event_type="assessment.answer_submitted",
            source="assessment_runtime",
            subject=question.topic,
            aggregate_type="assessment_session",
            aggregate_id=str(session_id),
            payload={"session_id": session_id, "presentation_id": presentation_id, "score": result.score},
            workspace_id=self.workspace_id,
            idempotency_key=f"assessment:answer:{presentation_id}",
        )
        await self.db.flush()
        evidence = LearningEvidence(
            workspace_id=self.workspace_id,
            event_id=event.event_id,
            subject=question.topic,
            evidence_type="assessment_answer",
            kind="assessment_result",
            value=result.score,
            summary=result.feedback,
            provenance={"attempt_id": attempt.id, "question_id": question.id, "evaluator": result.evaluated_by},
        )
        self.db.add(evidence)
        await self.db.flush()
        attempt.evidence = {**attempt.evidence, "evidence_id": evidence.id}
        await project_subject(self.db, workspace_id=self.workspace_id, subject=question.topic, event=event)
        proposal = await propose_for_event(self.db, event, workspace_id=self.workspace_id)
        await self.db.commit()
        await self.db.refresh(attempt)
        return {**self._attempt_view(attempt), "proposal_id": proposal.id if proposal else None, "event_id": event.event_id}

    async def finish(self, session_id: int) -> AssessmentSession:
        session = await self.db.scalar(select(AssessmentSession).where(AssessmentSession.id == session_id, AssessmentSession.workspace_id == self.workspace_id))
        if session is None:
            raise NotFoundError("assessment session not found")
        session.status = "completed"
        session.completed_at = datetime.utcnow()
        await self.db.commit()
        await self.db.refresh(session)
        return session

    @staticmethod
    def _attempt_view(attempt: AssessmentAttempt) -> dict:
        return {
            "attempt_id": attempt.id,
            "score": attempt.score,
            "evaluator": attempt.evaluator,
            "feedback": attempt.feedback,
            "evidence": attempt.evidence,
        }
