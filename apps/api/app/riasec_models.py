from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import JSON, CheckConstraint, DateTime, ForeignKey, String, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from .models import Base


class Instrument(Base):
    __tablename__ = "riasec_instruments"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    version: Mapped[str] = mapped_column(String(40), unique=True)
    release: Mapped[int] = mapped_column(unique=True)
    title: Mapped[str] = mapped_column(String(120))
    demonstration: Mapped[bool]
    attribution: Mapped[str] = mapped_column(String(400))
    source_url: Mapped[str] = mapped_column(String(400))
    license_url: Mapped[str] = mapped_column(String(400))


class Question(Base):
    __tablename__ = "riasec_questions"
    __table_args__ = (
        UniqueConstraint("instrument_id", "position", name="uq_riasec_question_position"),
        CheckConstraint("dimension IN ('R','I','A','S','E','C')", name="ck_riasec_question_dimension"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    instrument_id: Mapped[UUID] = mapped_column(ForeignKey("riasec_instruments.id"))
    position: Mapped[int]
    prompt: Mapped[str] = mapped_column(String(400))
    dimension: Mapped[str] = mapped_column(String(1))
    demonstration: Mapped[bool]


class Attempt(Base):
    __tablename__ = "riasec_attempts"
    __table_args__ = (UniqueConstraint("user_id", "instrument_id", name="uq_riasec_attempt_version"),)

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    instrument_id: Mapped[UUID] = mapped_column(ForeignKey("riasec_instruments.id"))
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    scoring_version: Mapped[str | None] = mapped_column(String(40))
    scores: Mapped[dict | None] = mapped_column(JSON(none_as_null=True).with_variant(
        JSONB(none_as_null=True), "postgresql"
    ))


class Answer(Base):
    __tablename__ = "riasec_answers"
    __table_args__ = (CheckConstraint("rating BETWEEN 1 AND 5", name="ck_riasec_answer_rating"),)

    attempt_id: Mapped[UUID] = mapped_column(ForeignKey("riasec_attempts.id", ondelete="CASCADE"), primary_key=True)
    question_id: Mapped[UUID] = mapped_column(ForeignKey("riasec_questions.id"), primary_key=True)
    rating: Mapped[int]
