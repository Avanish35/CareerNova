"""Add versioned assessments, attempts, and feature vectors."""
from uuid import NAMESPACE_URL, uuid5
import json

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0003_phase4"
down_revision = "0002_riasec"
branch_labels = depends_on = None

LIKERT = ["Strongly disagree", "Disagree", "Neutral", "Agree", "Strongly agree"]
PERSONALITY = {
    "extraversion": ("Talking through new ideas with a group energises me.", "I recharge by spending time alone."),
    "intuition": ("I enjoy imagining where a new idea might lead.", "I prefer starting with a concrete example I can observe."),
    "thinking": ("I start by comparing proposals against logical criteria.", "I start by considering how each plan affects the people involved."),
    "judging": ("I enjoy making a schedule before a project begins.", "I prefer to leave plans open as new information arrives."),
}
EMOTIONS = {
    "self_awareness": ("I notice when my mood affects my concentration.", "I often notice my frustration only after the situation has passed."),
    "self_regulation": ("I can pause when frustrated before choosing how to respond.", "I usually react to small setbacks before stopping to think."),
    "empathy": ("I try to understand why a classmate feels differently from me.", "I rarely consider what a worried classmate may be dealing with."),
    "social_skills": ("I can help everyone speak during a group disagreement.", "I find it hard to explain my view calmly in a difficult discussion."),
    "emotional_understanding": ("I can explain why an event could make someone both excited and nervous.", "I struggle to explain why two people react differently to the same news."),
}
STANDARD = [
    ("numerical", "A notebook costs 80 rupees. What is the price after a 25% discount?", ["20", "55", "60", "75"], 3),
    ("logical", "All library volunteers have badges. Tara is a library volunteer. What must be true?", ["Tara has a badge", "Everyone with a badge volunteers", "Tara runs the library", "Tara has no badge"], 1),
    ("verbal", "Which word is closest in meaning to brief?", ["Careful", "Short", "Bright", "Formal"], 2),
    ("spatial", "Turn an upward arrow a quarter turn clockwise. Where does it point?", ["Up", "Left", "Down", "Right"], 4),
    ("numerical", "Share 36 pencils equally among 9 students. How many does each get?", ["3", "4", "6", "9"], 2),
    ("logical", "What comes next in A, C, E, G?", ["H", "J", "I", "K"], 3),
    ("verbal", "Branch is to tree as petal is to what?", ["Flower", "Soil", "Water", "Root"], 1),
    ("spatial", "Which shape looks the same after a quarter turn about its centre?", ["Non-square rectangle", "Equilateral triangle", "Semicircle", "Square"], 4),
]
CHALLENGE = [
    ("numerical", "A tank is 3/5 full. Adding 18 litres makes it 9/10 full. What is its capacity?", ["30 L", "48 L", "60 L", "90 L"], 3),
    ("logical", "Everyone who finishes gets a stamp. Mira got no stamp. What follows?", ["Mira did not finish", "Mira never started", "Only Mira failed", "Mira finished late"], 1),
    ("verbal", "What does it mean to postpone a change pending further evidence?", ["Cancel it", "Wait for more evidence", "Collect evidence after changing it", "Make the change early"], 2),
    ("spatial", "Rotate (2, 1) by 90 degrees clockwise around the origin. What is the new point?", ["(-1, 2)", "(2, -1)", "(-2, -1)", "(1, -2)"], 4),
    ("numerical", "A price rises 20%, then falls 20% from the new price. What is the net effect?", ["4% higher", "4% lower", "Unchanged", "20% lower"], 2),
    ("logical", "Asha is taller than Bina. Chen is shorter than Bina. Dev is taller than Asha. Who is second tallest?", ["Bina", "Chen", "Asha", "Dev"], 3),
    ("verbal", "What is closest in meaning to tentative in the phrase tentative schedule?", ["Provisional", "Mandatory", "Repeated", "Detailed"], 1),
    ("spatial", "A painted 3 by 3 by 3 cube is cut into 27 unit cubes. How many have exactly two painted faces?", ["6", "8", "9", "12"], 4),
]


def bank(kind, difficulty, title, items, limit=None):
    if kind == "aptitude":
        questions = [dict(dimension=d, prompt=p, options=o, correct=c) for d, p, o, c in items]
    else:
        questions = [dict(dimension=d, prompt=items[d][i], options=LIKERT, reverse=bool(i))
                     for i in range(2) for d in items]
    for index, question in enumerate(questions, 1):
        question["id"] = f"q{index:02}"
    version = f"{kind}-{difficulty}-demo-1"
    return dict(id=uuid5(NAMESPACE_URL, f"careernova/{version}"), kind=kind, difficulty=difficulty,
                release=1, version=version, title=title, time_limit_seconds=limit, questions=questions)


def upgrade() -> None:
    document = sa.JSON(none_as_null=True).with_variant(JSONB(none_as_null=True), "postgresql")
    definitions = op.create_table(
        "assessment_definitions",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("kind", sa.String(32), nullable=False),
        sa.Column("difficulty", sa.String(24), nullable=False),
        sa.Column("release", sa.Integer(), nullable=False),
        sa.Column("version", sa.String(60), nullable=False, unique=True),
        sa.Column("title", sa.String(120), nullable=False),
        sa.Column("time_limit_seconds", sa.Integer()),
        sa.Column("questions", document, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("kind", "difficulty", "release", name="uq_assessment_release"),
        sa.CheckConstraint("time_limit_seconds IS NULL OR time_limit_seconds > 0", name="ck_assessment_limit"),
    )
    op.create_table(
        "assessment_attempts",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("definition_id", sa.Uuid(), sa.ForeignKey("assessment_definitions.id"), nullable=False),
        sa.Column("answers", document, nullable=False),
        sa.Column("scores", document),
        sa.Column("scoring_version", sa.String(40)),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("deadline_at", sa.DateTime(timezone=True)),
        sa.Column("completed_at", sa.DateTime(timezone=True)),
    )
    op.create_index("ix_assessment_attempts_user_completed", "assessment_attempts", ["user_id", "completed_at"])
    op.create_table(
        "student_feature_vectors",
        sa.Column("student_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("version", sa.String(40), nullable=False),
        sa.Column("generated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("features", document, nullable=False),
        sa.Column("raw", document, nullable=False),
        sa.Column("sources", document, nullable=False),
        sa.Column("missing", document, nullable=False),
    )
    rows = [
        bank("personality", "standard", "Personality preferences", PERSONALITY),
        bank("emotional_intelligence", "standard", "Emotional skills reflection", EMOTIONS),
        bank("aptitude", "standard", "Cognitive aptitude practice", STANDARD),
        bank("aptitude", "challenge", "Cognitive aptitude practice", CHALLENGE, limit=600),
    ]
    if op.get_context().as_sql:
        columns = [sa.column(key, sa.String() if key == "questions" else definitions.c[key].type)
                   for key in rows[0]]
        seed = sa.table("assessment_definitions", *columns)
        op.bulk_insert(seed, [dict(row, questions=json.dumps(row["questions"])) for row in rows])
    else:
        op.bulk_insert(definitions, rows)
    if op.get_context().dialect.name == "postgresql":
        for table in ("assessment_definitions", "assessment_attempts", "student_feature_vectors"):
            op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")


def downgrade() -> None:
    for table in ("student_feature_vectors", "assessment_attempts", "assessment_definitions"):
        op.drop_table(table)
