from __future__ import annotations

from datetime import datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from core.exceptions import AppError, NotFoundError
from models.interview import InterviewSession, InterviewTurn
from models.learning_event import LearningEvidence
from services.learning.event_bus import create_and_publish
from services.learning.projector import project_subject
from services.learning.runtime import propose_for_event


class InterviewRuntime:
    def __init__(self, db: AsyncSession, workspace_id: int = 1):
        self.db = db
        self.workspace_id = workspace_id

    async def create_session(self, subject: str, *, target_id: int | None = None, resume_material_id: int | None = None, jd_material_id: int | None = None, difficulty: int = 2) -> InterviewSession:
        session = InterviewSession(
            workspace_id=self.workspace_id,
            subject=subject,
            target_id=target_id,
            resume_material_id=resume_material_id,
            jd_material_id=jd_material_id,
            difficulty=difficulty,
            metadata_json={"question_strategy": "evidence_adaptive", "target_context": bool(target_id or jd_material_id)},
        )
        self.db.add(session)
        await self.db.flush()
        await create_and_publish(
            self.db,
            event_type="interview.started",
            source="interview_runtime",
            subject=subject,
            aggregate_type="interview_session",
            aggregate_id=str(session.id),
            payload={"session_id": session.id, "difficulty": difficulty},
            workspace_id=self.workspace_id,
            idempotency_key=f"interview:started:{session.id}",
        )
        await self.db.commit()
        await self.db.refresh(session)
        return session

    async def next_question(self, session_id: int) -> InterviewTurn:
        session = await self._get_session(session_id)
        if session.status != "active":
            raise AppError("interview session is not active", status_code=409, error_code="interview_not_active")
        count = await self.db.scalar(select(InterviewTurn.id).where(InterviewTurn.session_id == session_id).order_by(InterviewTurn.id.desc()).limit(1))
        sequence = int(count or 0) + 1
        previous = await self.db.scalar(select(InterviewTurn).where(InterviewTurn.session_id == session_id).order_by(InterviewTurn.sequence.desc()).limit(1))
        if previous is None:
            question = f"请结合你的项目经历，说明你在「{session.subject}」方向上解决过的一个复杂问题，以及如何验证结果。"
            reason = "岗位与目标能力基线问题"
        elif previous.evaluation.get("score", 0.0) < 0.6:
            question = "请补充刚才方案中的关键技术取舍、失败情况和你如何定位问题。"
            reason = "上一轮证据不足，追问关键取舍"
        else:
            question = "如果把刚才的方案交给真实用户，你会如何处理边界条件、成本和可观测性？"
            reason = "上一轮已具备基础证据，验证迁移能力"
        turn = InterviewTurn(workspace_id=self.workspace_id, session_id=session.id, sequence=sequence, question=question, followup_reason=reason)
        self.db.add(turn)
        await self.db.commit()
        await self.db.refresh(turn)
        return turn

    async def submit_turn(self, session_id: int, turn_id: int, answer: str) -> dict:
        session = await self._get_session(session_id)
        turn = await self.db.scalar(select(InterviewTurn).where(InterviewTurn.id == turn_id, InterviewTurn.session_id == session_id, InterviewTurn.workspace_id == self.workspace_id))
        if turn is None:
            raise NotFoundError("interview turn not found")
        if turn.status == "submitted":
            return self._turn_view(turn)
        score = self._heuristic_score(answer)
        evaluation = {
            "score": score,
            "dimensions": {
                "specificity": min(1.0, len(answer) / 500),
                "reasoning": 0.75 if any(word in answer.lower() for word in ("因为", "因此", "trade-off", "取舍", "验证")) else 0.35,
                "evidence": 0.8 if any(word in answer.lower() for word in ("指标", "测试", "日志", "结果")) else 0.3,
            },
            "confidence": 0.55,
            "evaluated_by": "deterministic_baseline",
        }
        turn.answer = answer
        turn.evaluation = evaluation
        turn.status = "submitted"
        turn.submitted_at = datetime.utcnow()
        event = await create_and_publish(
            self.db,
            event_type="interview.turn_submitted",
            source="interview_runtime",
            subject=session.subject,
            aggregate_type="interview_session",
            aggregate_id=str(session.id),
            payload={"session_id": session.id, "turn_id": turn.id, "score": score},
            workspace_id=self.workspace_id,
            idempotency_key=f"interview:turn:{turn.id}",
        )
        await self.db.flush()
        evidence = LearningEvidence(
            workspace_id=self.workspace_id,
            event_id=event.event_id,
            subject=session.subject,
            evidence_type="interview_answer",
            kind="interview_evaluation",
            value=score,
            summary=f"Interview turn {turn.sequence} evaluated with score {score:.2f}.",
            provenance={"turn_id": turn.id, "session_id": session.id, "evaluation": evaluation},
        )
        self.db.add(evidence)
        await self.db.flush()
        turn.evidence_id = evidence.id
        await project_subject(self.db, workspace_id=self.workspace_id, subject=session.subject, event=event)
        proposal = await propose_for_event(self.db, event, workspace_id=self.workspace_id)
        await self.db.commit()
        await self.db.refresh(turn)
        return {**self._turn_view(turn), "proposal_id": proposal.id if proposal else None, "event_id": event.event_id}

    async def finish(self, session_id: int) -> InterviewSession:
        session = await self._get_session(session_id)
        session.status = "completed"
        session.completed_at = datetime.utcnow()
        await create_and_publish(
            self.db,
            event_type="interview.completed",
            source="interview_runtime",
            subject=session.subject,
            aggregate_type="interview_session",
            aggregate_id=str(session.id),
            payload={"session_id": session.id},
            workspace_id=self.workspace_id,
            idempotency_key=f"interview:completed:{session.id}",
        )
        await self.db.commit()
        await self.db.refresh(session)
        return session

    async def _get_session(self, session_id: int) -> InterviewSession:
        session = await self.db.scalar(select(InterviewSession).where(InterviewSession.id == session_id, InterviewSession.workspace_id == self.workspace_id))
        if session is None:
            raise NotFoundError("interview session not found")
        return session

    @staticmethod
    def _heuristic_score(answer: str) -> float:
        score = 0.25
        if len(answer) >= 120:
            score += 0.2
        if len(answer) >= 300:
            score += 0.15
        if any(word in answer.lower() for word in ("因为", "因此", "取舍", "trade-off", "原因")):
            score += 0.15
        if any(word in answer.lower() for word in ("测试", "指标", "日志", "结果", "验证")):
            score += 0.15
        return min(0.95, score)

    @staticmethod
    def _turn_view(turn: InterviewTurn) -> dict:
        return {
            "turn_id": turn.id,
            "sequence": turn.sequence,
            "question": turn.question,
            "answer": turn.answer,
            "evaluation": turn.evaluation,
            "evidence_id": turn.evidence_id,
            "followup_reason": turn.followup_reason,
            "status": turn.status,
        }
