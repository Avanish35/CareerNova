"""Create accounts, student profiles, academic records, and consent history."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0001_profiles"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "users",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("role", sa.String(20), nullable=False, server_default="student"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint(
            "role IN ('student', 'counsellor', 'administrator', 'researcher')", name="ck_users_role"
        ),
    )
    op.create_table(
        "student_profiles",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, unique=True),
        sa.Column("grade", sa.Integer(), nullable=False),
        sa.Column("board", sa.String(80), nullable=False),
        sa.Column("stream", sa.String(80)),
        sa.Column("interests", sa.JSON().with_variant(JSONB(), "postgresql"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("grade BETWEEN 9 AND 12", name="ck_student_profiles_grade"),
        sa.CheckConstraint("grade >= 11 OR stream IS NULL", name="ck_student_profiles_stream_grade"),
    )
    op.create_table(
        "academic_records",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "profile_id", sa.Uuid(), sa.ForeignKey("student_profiles.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("subject", sa.String(80), nullable=False),
        sa.Column("subject_key", sa.String(240), nullable=False),
        sa.Column("marks", sa.Numeric(7, 2), nullable=False),
        sa.Column("maximum_marks", sa.Numeric(7, 2), nullable=False),
        sa.UniqueConstraint("profile_id", "subject_key", name="uq_academic_records_profile_subject"),
        sa.CheckConstraint(
            "maximum_marks > 0 AND marks >= 0 AND marks <= maximum_marks",
            name="ck_academic_records_range",
        ),
    )
    op.create_table(
        "consent_records",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("recorded_by", sa.Uuid(), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("purpose", sa.String(24), nullable=False),
        sa.Column("granted", sa.Boolean(), nullable=False),
        sa.Column("policy_version", sa.String(20), nullable=False),
        sa.Column("sequence", sa.Integer(), nullable=False),
        sa.Column("recorded_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("user_id", "sequence", name="uq_consent_records_user_sequence"),
        sa.CheckConstraint(
            "purpose IN ('student_assent', 'guardian_authorisation', 'research_preference')",
            name="ck_consent_records_purpose",
        ),
    )
    # The API connects as the table owner. PostgREST roles have no row policy.
    if op.get_context().dialect.name == "postgresql":
        op.execute("ALTER TABLE users ENABLE ROW LEVEL SECURITY")
        op.execute("ALTER TABLE student_profiles ENABLE ROW LEVEL SECURITY")
        op.execute("ALTER TABLE academic_records ENABLE ROW LEVEL SECURITY")
        op.execute("ALTER TABLE consent_records ENABLE ROW LEVEL SECURITY")


def downgrade() -> None:
    op.drop_table("consent_records")
    op.drop_table("academic_records")
    op.drop_table("student_profiles")
    op.drop_table("users")
