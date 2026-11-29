"""Persist counsellor grants, evaluations, feedback and catalogue releases."""
import sqlalchemy as sa
from alembic import op

revision = "0006_dashboards"
down_revision = "0005_rag"
branch_labels = depends_on = None


def upgrade() -> None:
    op.add_column("career_documents", sa.Column("withdrawn_at", sa.DateTime(timezone=True)))
    op.create_table(
        "counselling_access",
        sa.Column("student_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("counsellor_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("assigned", sa.Boolean(), nullable=False),
        sa.Column("guardian_approved", sa.Boolean(), nullable=False),
        sa.Column("student_agreed", sa.Boolean(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("administrator_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="SET NULL")),
    )
    op.create_index("ix_counselling_access_counsellor", "counselling_access", ["counsellor_id"])
    op.create_table(
        "expert_evaluations",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("student_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("counsellor_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("career_id", sa.Uuid(), sa.ForeignKey("career_profiles.id"), nullable=False),
        sa.Column("rating", sa.Integer(), nullable=False),
        sa.Column("rationale", sa.Text(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("rating BETWEEN 1 AND 5", name="ck_expert_evaluation_rating"),
        sa.UniqueConstraint("student_id", "counsellor_id", "career_id", name="uq_expert_evaluation_career"),
    )
    op.create_table(
        "student_feedback",
        sa.Column("report_id", sa.Uuid(), sa.ForeignKey("career_explanation_reports.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("rating", sa.Integer(), nullable=False),
        sa.Column("feedback", sa.Text(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("rating BETWEEN 1 AND 5", name="ck_student_feedback_rating"),
    )
    op.create_table(
        "catalogue_releases",
        sa.Column("version", sa.String(60), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    if op.get_context().dialect.name == "postgresql":
        for table in ("counselling_access", "expert_evaluations", "student_feedback", "catalogue_releases"):
            op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")


def downgrade() -> None:
    for table in ("catalogue_releases", "student_feedback", "expert_evaluations", "counselling_access"):
        op.drop_table(table)
    op.drop_column("career_documents", "withdrawn_at")
