from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from core.database import get_db
from schemas.assessment import CreateAssessmentRequest, SubmitAssessmentAnswer
from services.assessment.runtime import AssessmentRuntime

router = APIRouter(prefix="/assessment")


def _workspace(request: Request) -> int:
    actor = getattr(request.state, "actor", None)
    return actor.workspace_id if actor else 1


@router.post("/sessions")
async def create_session(body: CreateAssessmentRequest, request: Request, db: AsyncSession = Depends(get_db)):
    session = await AssessmentRuntime(db, _workspace(request)).create_session(body.subject, body.mode)
    return {"session": {"id": session.id, "subject": session.subject, "mode": session.mode, "status": session.status}}


@router.get("/sessions/{session_id}/next")
async def next_question(session_id: int, request: Request, db: AsyncSession = Depends(get_db)):
    session, presentation, question = await AssessmentRuntime(db, _workspace(request)).present_question(session_id)
    return {"session_id": session.id, "presentation_id": presentation.id, "sequence": presentation.sequence, "question": question.to_dict(include_answer=False)}


@router.post("/sessions/{session_id}/answers")
async def submit_answer(session_id: int, body: SubmitAssessmentAnswer, request: Request, db: AsyncSession = Depends(get_db)):
    return await AssessmentRuntime(db, _workspace(request)).submit_answer(session_id, body.presentation_id, body.user_answer)


@router.post("/sessions/{session_id}/finish")
async def finish_session(session_id: int, request: Request, db: AsyncSession = Depends(get_db)):
    session = await AssessmentRuntime(db, _workspace(request)).finish(session_id)
    return {"session": {"id": session.id, "status": session.status, "completed_at": session.completed_at.isoformat() if session.completed_at else None}}
