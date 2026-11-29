from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import DateTime, ForeignKey, String, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from .assessment_models import snapshot_json
from .models import Base


class CareerProfile(Base):
    __tablename__ = "career_profiles"
    __table_args__ = (UniqueConstraint("catalogue_version", "key", name="uq_career_profile_version_key"),)

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    catalogue_version: Mapped[str] = mapped_column(String(60))
    key: Mapped[str] = mapped_column(String(80))
    title: Mapped[str] = mapped_column(String(120))
    description: Mapped[str] = mapped_column(String(400))
    targets: Mapped[dict] = mapped_column(snapshot_json)


class RecommendationRun(Base):
    __tablename__ = "recommendation_runs"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    student_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    algorithm_version: Mapped[str] = mapped_column(String(40))
    weights_version: Mapped[str] = mapped_column(String(40))
    catalogue_version: Mapped[str] = mapped_column(String(60))
    feature_version: Mapped[str] = mapped_column(String(40))
    top_k: Mapped[int]
    weights: Mapped[dict] = mapped_column(snapshot_json)
    inputs: Mapped[dict] = mapped_column(snapshot_json)


class RecommendationItem(Base):
    __tablename__ = "recommendation_items"
    __table_args__ = (UniqueConstraint("run_id", "career_profile_id", name="uq_recommendation_run_career"),)

    run_id: Mapped[UUID] = mapped_column(ForeignKey("recommendation_runs.id", ondelete="CASCADE"), primary_key=True)
    rank: Mapped[int] = mapped_column(primary_key=True)
    career_profile_id: Mapped[UUID] = mapped_column(ForeignKey("career_profiles.id"))
    result: Mapped[dict] = mapped_column(snapshot_json)
