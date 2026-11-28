from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import JSON, CheckConstraint, DateTime, ForeignKey, Index, String, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from .models import Base

snapshot_json = JSON(none_as_null=True).with_variant(JSONB(none_as_null=True), "postgresql")


class AssessmentDefinition(Base):
    __tablename__ = "assessment_definitions"
    __table_args__ = (
        UniqueConstraint("kind", "difficulty", "release", name="uq_assessment_release"),
        CheckConstraint("time_limit_seconds IS NULL OR time_limit_seconds > 0", name="ck_assessment_limit"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    kind: Mapped[str] = mapped_column(String(32))
    difficulty: Mapped[str] = mapped_column(String(24))
    release: Mapped[int]
    version: Mapped[str] = mapped_column(String(60), unique=True)
    title: Mapped[str] = mapped_column(String(120))
    time_limit_seconds: Mapped[int | None]
    questions: Mapped[list[dict]] = mapped_column(snapshot_json)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class AssessmentAttempt(Base):
    __tablename__ = "assessment_attempts"
    __table_args__ = (Index("ix_assessment_attempts_user_completed", "user_id", "completed_at"),)

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    definition_id: Mapped[UUID] = mapped_column(ForeignKey("assessment_definitions.id"))
    answers: Mapped[dict[str, int]] = mapped_column(snapshot_json)
    scores: Mapped[dict | None] = mapped_column(snapshot_json)
    scoring_version: Mapped[str | None] = mapped_column(String(40))
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    deadline_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class StudentFeatures(Base):
    __tablename__ = "student_feature_vectors"

    student_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    version: Mapped[str] = mapped_column(String(40))
    generated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    features: Mapped[dict] = mapped_column(snapshot_json)
    raw: Mapped[dict] = mapped_column(snapshot_json)
    sources: Mapped[dict] = mapped_column(snapshot_json)
    missing: Mapped[list[str]] = mapped_column(snapshot_json)
