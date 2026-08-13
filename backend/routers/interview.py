from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from core.database import get_db
from schemas.interview import CreateInterviewRequest, SubmitInterviewTurn
from services.interview.runtime import InterviewRuntime

router = APIRouter(prefix="/interviews")


@router.post("/sessions")
async def create_session(body: CreateInterviewRequest, db: AsyncSession = Depends(get_db)):
    session = await InterviewRuntime(db).create_session(
        body.subject,
        target_id=body.target_id,
        resume_material_id=body.resume_material_id,
        jd_material_id=body.jd_material_id,
        difficulty=body.difficulty,
    )
    return {"session": {"id": session.id, "subject": session.subject, "difficulty": session.difficulty, "status": session.status}}


@router.get("/{session_id}/next")
async def next_question(session_id: int, db: AsyncSession = Depends(get_db)):
    turn = await InterviewRuntime(db).next_question(session_id)
    return {"turn": {"id": turn.id, "sequence": turn.sequence, "question": turn.question, "followup_reason": turn.followup_reason, "status": turn.status}}


@router.post("/{session_id}/turns")
async def submit_turn(session_id: int, body: SubmitInterviewTurn, db: AsyncSession = Depends(get_db)):
    return await InterviewRuntime(db).submit_turn(session_id, body.turn_id, body.answer)
