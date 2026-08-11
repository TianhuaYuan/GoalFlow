"""自测：题库 + 答题记录（M4 自适应闭环的数据源）。"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, JSON, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from core.database import Base
from core.workspace import WorkspaceScopedMixin


class QuizQuestion(WorkspaceScopedMixin, Base):
    __tablename__ = "quiz_questions"

    id: Mapped[int] = mapped_column(primary_key=True)
    topic: Mapped[str] = mapped_column(String(128), index=True)
    question: Mapped[str] = mapped_column(Text)
    options: Mapped[list | None] = mapped_column(JSON, nullable=True)  # 选择题选项
    answer: Mapped[str] = mapped_column(Text, default="")
    explanation: Mapped[str] = mapped_column(Text, default="")
    difficulty: Mapped[int] = mapped_column(Integer, default=1)  # 1-5
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())

    def to_dict(self, *, include_answer: bool = False) -> dict:
        d = {
            "id": self.id,
            "topic": self.topic,
            "question": self.question,
            "options": self.options,
            "difficulty": self.difficulty,
        }
        if include_answer:
            d["answer"] = self.answer
            d["explanation"] = self.explanation
        return d


class QuizAttempt(WorkspaceScopedMixin, Base):
    __tablename__ = "quiz_attempts"

    id: Mapped[int] = mapped_column(primary_key=True)
    question_id: Mapped[int] = mapped_column(ForeignKey("quiz_questions.id"), index=True)
    topic: Mapped[str] = mapped_column(String(128), index=True)
    user_answer: Mapped[str] = mapped_column(Text, default="")
    score: Mapped[float] = mapped_column(Float, default=0.0)  # 0-1
    is_correct: Mapped[bool] = mapped_column(Boolean, default=False)
    evaluated_by: Mapped[str] = mapped_column(String(16), default="code")  # code/llm
    judge_feedback: Mapped[str] = mapped_column(Text, default="")  # 证据化评分反馈
    idempotency_key: Mapped[str | None] = mapped_column(String(160), unique=True, nullable=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
