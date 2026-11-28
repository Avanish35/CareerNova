"""Create and seed versioned RIASEC instruments, questions, and attempts."""

from uuid import NAMESPACE_URL, uuid5

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0002_riasec"
down_revision = "0001_profiles"
branch_labels = None
depends_on = None

VERSION = "careernova-demo-1"
# The first activity in each group is adapted from the public-domain IPIP ORVIS
# Production, Analysis, Creativity, Altruism, Leadership and Organization scales.
ITEMS = {
    "R": (
        "Make something useful from pieces of wood.",
        "Put together a small working model using simple tools.",
        "Adjust a bicycle so its brakes work smoothly.",
    ),
    "I": (
        "Work through a puzzle that takes several steps to solve.",
        "Compare how quickly seedlings grow under different lights.",
        "Look for an explanation when two experiments give different results.",
    ),
    "A": (
        "Create an original drawing or painting.",
        "Invent a soundscape for a short video.",
        "Sketch a new visual theme for the school magazine.",
    ),
    "S": (
        "Help someone with a problem they are facing.",
        "Show a younger student a new way to study.",
        "Help a new member feel welcome in a school club.",
    ),
    "E": (
        "Take the lead when a group needs to decide what to do.",
        "Pitch an idea for a student-run event and recruit volunteers.",
        "Persuade local shops to support a school fundraiser.",
    ),
    "C": (
        "Make a timetable to coordinate several people's tasks.",
        "Sort a collection of files using a consistent naming system.",
        "Check a list of supplies against the number actually received.",
    ),
}


def upgrade() -> None:
    instruments = op.create_table(
        "riasec_instruments",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("version", sa.String(40), nullable=False, unique=True),
        sa.Column("release", sa.Integer(), nullable=False, unique=True),
        sa.Column("title", sa.String(120), nullable=False),
        sa.Column("demonstration", sa.Boolean(), nullable=False),
        sa.Column("attribution", sa.String(400), nullable=False),
        sa.Column("source_url", sa.String(400), nullable=False),
        sa.Column("license_url", sa.String(400), nullable=False),
    )
    questions = op.create_table(
        "riasec_questions",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("instrument_id", sa.Uuid(), sa.ForeignKey("riasec_instruments.id"), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("prompt", sa.String(400), nullable=False),
        sa.Column("dimension", sa.String(1), nullable=False),
        sa.Column("demonstration", sa.Boolean(), nullable=False),
        sa.UniqueConstraint("instrument_id", "position", name="uq_riasec_question_position"),
        sa.CheckConstraint("dimension IN ('R','I','A','S','E','C')", name="ck_riasec_question_dimension"),
    )
    op.create_table(
        "riasec_attempts",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("instrument_id", sa.Uuid(), sa.ForeignKey("riasec_instruments.id"), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("completed_at", sa.DateTime(timezone=True)),
        sa.Column("scoring_version", sa.String(40)),
        sa.Column("scores", sa.JSON(none_as_null=True).with_variant(JSONB(none_as_null=True), "postgresql")),
        sa.UniqueConstraint("user_id", "instrument_id", name="uq_riasec_attempt_version"),
    )
    op.create_table(
        "riasec_answers",
        sa.Column("attempt_id", sa.Uuid(), sa.ForeignKey("riasec_attempts.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("question_id", sa.Uuid(), sa.ForeignKey("riasec_questions.id"), primary_key=True),
        sa.Column("rating", sa.Integer(), nullable=False),
        sa.CheckConstraint("rating BETWEEN 1 AND 5", name="ck_riasec_answer_rating"),
    )
    instrument_id = uuid5(NAMESPACE_URL, f"careernova/riasec/{VERSION}")
    op.bulk_insert(instruments, [{
        "id": instrument_id, "version": VERSION, "release": 1, "title": "RIASEC interest explorer",
        "demonstration": True,
        "attribution": "CareerNova demonstration activities. Six prompts adapt public-domain IPIP ORVIS items "
                       "(Pozzebon, Visser, Ashton, Lee and Goldberg, 2010).",
        "source_url": "https://ipip.ori.org/newORVISKey.htm",
        "license_url": "https://www.ipip.ori.org/",
    }])
    # Interleave the dimensions instead of grouping similar prompts together.
    items = [(dimension, prompt) for batch in zip(*ITEMS.values(), strict=True)
             for dimension, prompt in zip(ITEMS, batch, strict=True)]
    op.bulk_insert(questions, [
        {"id": uuid5(instrument_id, str(position)), "instrument_id": instrument_id,
         "position": position, "prompt": prompt, "dimension": dimension, "demonstration": True}
        for position, (dimension, prompt) in enumerate(items, start=1)
    ])
    if op.get_context().dialect.name == "postgresql":
        for table in ("riasec_instruments", "riasec_questions", "riasec_attempts", "riasec_answers"):
            op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")


def downgrade() -> None:
    for table in ("riasec_answers", "riasec_attempts", "riasec_questions", "riasec_instruments"):
        op.drop_table(table)
