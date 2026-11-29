from datetime import date, datetime
from uuid import UUID, uuid4

from pgvector.sqlalchemy import VECTOR
from sqlalchemy import JSON, CheckConstraint, DateTime, ForeignKey, String, Text, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from ...assessment_models import snapshot_json
from ...models import Base

EMBEDDING_MODEL = "text-embedding-3-small"
EMBEDDING_DIMENSIONS = 1536
vector_column = VECTOR(EMBEDDING_DIMENSIONS).with_variant(JSON(), "sqlite")


class CareerDocument(Base):
    __tablename__ = "career_documents"
    __table_args__ = (
        UniqueConstraint("career_profile_id", "source_url", "revision", name="uq_career_document_revision"),
        CheckConstraint("revision > 0", name="ck_career_document_revision"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    career_profile_id: Mapped[UUID] = mapped_column(ForeignKey("career_profiles.id"))
    title: Mapped[str] = mapped_column(String(160))
    publisher: Mapped[str] = mapped_column(String(160))
    source_url: Mapped[str] = mapped_column(String(2048))
    revision: Mapped[int]
    published_on: Mapped[date | None]
    verified_on: Mapped[date]
    content_hash: Mapped[str] = mapped_column(String(64))
    source_text: Mapped[str] = mapped_column(Text)
    embedding_model: Mapped[str] = mapped_column(String(60))
    chunker_version: Mapped[str] = mapped_column(String(40))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    withdrawn_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class DocumentChunk(Base):
    __tablename__ = "document_chunks"
    __table_args__ = (UniqueConstraint("document_id", "position", name="uq_document_chunk_position"),)

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    document_id: Mapped[UUID] = mapped_column(ForeignKey("career_documents.id", ondelete="CASCADE"))
    position: Mapped[int]
    text: Mapped[str] = mapped_column(Text)
    embedding: Mapped[list[float]] = mapped_column(vector_column)


class ExplanationReport(Base):
    __tablename__ = "career_explanation_reports"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    run_id: Mapped[UUID] = mapped_column(ForeignKey("recommendation_runs.id", ondelete="CASCADE"), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    prompt_version: Mapped[str] = mapped_column(String(40))
    embedding_model: Mapped[str] = mapped_column(String(60))
    embedding_dimensions: Mapped[int]
    explanation_model: Mapped[str | None] = mapped_column(String(100))
    minimum_similarity: Mapped[float]
    retrieved: Mapped[dict] = mapped_column(snapshot_json)
    careers: Mapped[list[dict]] = mapped_column(snapshot_json)
