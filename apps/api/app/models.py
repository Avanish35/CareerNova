from datetime import datetime
from decimal import Decimal
from uuid import UUID, uuid4

from sqlalchemy import JSON, CheckConstraint, DateTime, ForeignKey, Numeric, String, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint("role IN ('student', 'counsellor', 'administrator', 'researcher')", name="ck_users_role"),
    )

    # Supabase owns the identity and credentials. The JWT subject is the local key.
    id: Mapped[UUID] = mapped_column(primary_key=True)
    role: Mapped[str] = mapped_column(String(20), server_default="student")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class StudentProfile(Base):
    __tablename__ = "student_profiles"
    __table_args__ = (
        CheckConstraint("grade BETWEEN 9 AND 12", name="ck_student_profiles_grade"),
        CheckConstraint("grade >= 11 OR stream IS NULL", name="ck_student_profiles_stream_grade"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), unique=True)
    grade: Mapped[int]
    board: Mapped[str] = mapped_column(String(80))
    stream: Mapped[str | None] = mapped_column(String(80))
    interests: Mapped[list[str]] = mapped_column(JSON().with_variant(JSONB(), "postgresql"))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    marks: Mapped[list["AcademicRecord"]] = relationship(
        cascade="all, delete-orphan", order_by="AcademicRecord.subject_key",
    )


class AcademicRecord(Base):
    __tablename__ = "academic_records"
    __table_args__ = (
        UniqueConstraint("profile_id", "subject_key", name="uq_academic_records_profile_subject"),
        CheckConstraint(
            "maximum_marks > 0 AND marks >= 0 AND marks <= maximum_marks",
            name="ck_academic_records_range",
        ),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    profile_id: Mapped[UUID] = mapped_column(ForeignKey("student_profiles.id", ondelete="CASCADE"))
    subject: Mapped[str] = mapped_column(String(80))
    subject_key: Mapped[str] = mapped_column(String(240))
    marks: Mapped[Decimal] = mapped_column(Numeric(7, 2))
    maximum_marks: Mapped[Decimal] = mapped_column(Numeric(7, 2))


class ConsentRecord(Base):
    __tablename__ = "consent_records"
    __table_args__ = (
        UniqueConstraint("user_id", "sequence", name="uq_consent_records_user_sequence"),
        CheckConstraint(
            "purpose IN ('student_assent', 'guardian_authorisation', 'research_preference')",
            name="ck_consent_records_purpose",
        ),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    recorded_by: Mapped[UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    purpose: Mapped[str] = mapped_column(String(24))
    granted: Mapped[bool]
    policy_version: Mapped[str] = mapped_column(String(20))
    sequence: Mapped[int]
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
