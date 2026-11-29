from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, String, Text, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from .models import Base


class CounsellingAccess(Base):
    __tablename__ = "counselling_access"
    __table_args__ = (Index("ix_counselling_access_counsellor", "counsellor_id"),)

    student_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    counsellor_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    assigned: Mapped[bool]
    guardian_approved: Mapped[bool]
    student_agreed: Mapped[bool]
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    administrator_id: Mapped[UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))


class ExpertEvaluation(Base):
    __tablename__ = "expert_evaluations"
    __table_args__ = (
        CheckConstraint("rating BETWEEN 1 AND 5", name="ck_expert_evaluation_rating"),
        UniqueConstraint("student_id", "counsellor_id", "career_id", name="uq_expert_evaluation_career"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    student_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    counsellor_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    career_id: Mapped[UUID] = mapped_column(ForeignKey("career_profiles.id"))
    rating: Mapped[int]
    rationale: Mapped[str] = mapped_column(Text)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class StudentFeedback(Base):
    __tablename__ = "student_feedback"
    __table_args__ = (CheckConstraint("rating BETWEEN 1 AND 5", name="ck_student_feedback_rating"),)

    report_id: Mapped[UUID] = mapped_column(ForeignKey("career_explanation_reports.id", ondelete="CASCADE"), primary_key=True)
    rating: Mapped[int]
    feedback: Mapped[str] = mapped_column(Text)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class CatalogueRelease(Base):
    __tablename__ = "catalogue_releases"

    version: Mapped[str] = mapped_column(String(60), primary_key=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
