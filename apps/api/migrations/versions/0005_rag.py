"""Add curated career evidence, pgvector chunks and explanation reports."""
import sqlalchemy as sa
from alembic import op
from pgvector.sqlalchemy import VECTOR
from sqlalchemy.dialects.postgresql import JSONB

revision = "0005_rag"
down_revision = "0004_recommendations"
branch_labels = depends_on = None


def upgrade() -> None:
    postgres = op.get_context().dialect.name == "postgresql"
    if postgres:
        op.execute("CREATE EXTENSION IF NOT EXISTS vector")

    op.create_table(
        "career_documents",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("career_profile_id", sa.Uuid(), sa.ForeignKey("career_profiles.id"), nullable=False),
        sa.Column("title", sa.String(160), nullable=False),
        sa.Column("publisher", sa.String(160), nullable=False),
        sa.Column("source_url", sa.String(2048), nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("published_on", sa.Date()),
        sa.Column("verified_on", sa.Date(), nullable=False),
        sa.Column("content_hash", sa.String(64), nullable=False),
        sa.Column("source_text", sa.Text(), nullable=False),
        sa.Column("embedding_model", sa.String(60), nullable=False),
        sa.Column("chunker_version", sa.String(40), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("career_profile_id", "source_url", "revision", name="uq_career_document_revision"),
        sa.CheckConstraint("revision > 0", name="ck_career_document_revision"),
    )
    op.create_table(
        "document_chunks",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("document_id", sa.Uuid(), sa.ForeignKey("career_documents.id", ondelete="CASCADE"), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("embedding", VECTOR(1536).with_variant(sa.JSON(), "sqlite"), nullable=False),
        sa.UniqueConstraint("document_id", "position", name="uq_document_chunk_position"),
    )
    document_json = sa.JSON(none_as_null=True).with_variant(JSONB(none_as_null=True), "postgresql")
    op.create_table(
        "career_explanation_reports",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("run_id", sa.Uuid(), sa.ForeignKey("recommendation_runs.id", ondelete="CASCADE"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("prompt_version", sa.String(40), nullable=False),
        sa.Column("embedding_model", sa.String(60), nullable=False),
        sa.Column("embedding_dimensions", sa.Integer(), nullable=False),
        sa.Column("explanation_model", sa.String(100)),
        sa.Column("minimum_similarity", sa.Float(), nullable=False),
        sa.Column("retrieved", document_json, nullable=False),
        sa.Column("careers", document_json, nullable=False),
    )
    op.create_index("ix_career_explanation_reports_run_id", "career_explanation_reports", ["run_id"])
    if postgres:
        for table in ("career_documents", "document_chunks", "career_explanation_reports"):
            op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")


def downgrade() -> None:
    for table in ("career_explanation_reports", "document_chunks", "career_documents"):
        op.drop_table(table)
