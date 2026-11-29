"""Create versioned demonstration career targets and recommendation runs."""
import json
from uuid import NAMESPACE_URL, uuid5

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0004_recommendations"
down_revision = "0003_phase4"
branch_labels = depends_on = None

CATALOGUE = "careernova-demo-careers-v1"
KEYS = {
    "riasec": ("R", "I", "A", "S", "E", "C"),
    "personality": ("extraversion", "intuition", "thinking", "judging"),
    "aptitude": ("numerical", "logical", "verbal", "spatial"),
    "emotional_intelligence": ("self_awareness", "self_regulation", "empathy", "social_skills", "emotional_understanding"),
}

# Each string supplies target tenths in KEYS order. These are illustrative
# modelling inputs, not measured occupational norms or admission cutoffs.
CAREERS = [
    ("software-development", "Software development", "Build and test software for users.", "583245", "4766", "7825", "56555", "mathematics computer-science"),
    ("civil-engineering", "Civil engineering", "Plan structures and infrastructure.", "872356", "4567", "7858", "56656", "mathematics physics"),
    ("electronics-technician", "Electronics technician", "Test and maintain electronic equipment.", "872246", "4457", "6757", "55655", "science mathematics"),
    ("architecture", "Architecture", "Design buildings and consider how people use spaces.", "738454", "4746", "6559", "56665", "mathematics art"),
    ("graphic-design", "Graphic design", "Communicate ideas through layout and visual design.", "439454", "4734", "4358", "55655", "art english"),
    ("animation", "Animation", "Create moving imagery and visual stories.", "449343", "3735", "4458", "55655", "art computer-science"),
    ("journalism", "Journalism", "Investigate and communicate stories of public interest.", "367784", "6755", "4584", "67777", "english social-science"),
    ("teaching", "Teaching", "Help learners understand and practise new ideas.", "352954", "6537", "4574", "68687", "english social-science"),
    ("social-work", "Social work", "Help people navigate services and community challenges.", "342873", "5735", "4574", "68988", "social-science english"),
    ("physiotherapy", "Physiotherapy", "Support movement and rehabilitation.", "672844", "5546", "5587", "67777", "biology science"),
    ("nursing", "Nursing", "Provide and coordinate patient care.", "672856", "4537", "6686", "68988", "biology science"),
    ("environmental-science", "Environmental science", "Investigate environmental systems and change.", "782455", "4756", "7766", "56765", "science biology"),
    ("agriculture", "Agriculture and horticulture", "Grow and manage plants and other agricultural resources.", "873454", "4546", "6557", "56655", "science biology"),
    ("accounting", "Accounting", "Maintain and interpret financial records.", "352359", "3558", "8854", "56655", "accountancy mathematics"),
    ("data-analysis", "Data analysis", "Interpret data to answer practical questions.", "382458", "3767", "8955", "56655", "mathematics computer-science"),
    ("logistics", "Logistics and supply chain", "Coordinate the movement and availability of goods.", "563668", "5568", "7757", "56676", "mathematics business-studies"),
    ("marketing", "Marketing", "Understand audiences and communicate the value of products.", "456795", "6735", "5675", "67787", "business-studies english"),
    ("hospitality", "Hospitality operations", "Coordinate guest services and daily operations.", "542875", "6537", "5565", "67887", "english business-studies"),
    ("culinary-arts", "Culinary arts", "Prepare food and develop menus.", "846653", "4546", "5467", "57776", "science art"),
    ("mechanical-trades", "Mechanical trades", "Maintain and repair mechanical systems.", "872345", "4456", "6768", "55655", "science mathematics"),
]


def career_rows():
    for key, title, description, *rubric, subjects in CAREERS:
        targets = {group: {feature: int(value) / 10 for feature, value in zip(keys, values, strict=True)}
                   for (group, keys), values in zip(KEYS.items(), rubric, strict=True)}
        targets["academics"] = {subject.replace("-", " "): 0.7 for subject in subjects.split()}
        yield dict(id=uuid5(NAMESPACE_URL, f"careernova/{CATALOGUE}/{key}"), catalogue_version=CATALOGUE,
                   key=key, title=title, description=description, targets=targets)


def upgrade() -> None:
    document = sa.JSON(none_as_null=True).with_variant(JSONB(none_as_null=True), "postgresql")
    careers = op.create_table(
        "career_profiles",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("catalogue_version", sa.String(60), nullable=False),
        sa.Column("key", sa.String(80), nullable=False),
        sa.Column("title", sa.String(120), nullable=False),
        sa.Column("description", sa.String(400), nullable=False),
        sa.Column("targets", document, nullable=False),
        sa.UniqueConstraint("catalogue_version", "key", name="uq_career_profile_version_key"),
    )
    op.create_table(
        "recommendation_runs",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("student_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("algorithm_version", sa.String(40), nullable=False),
        sa.Column("weights_version", sa.String(40), nullable=False),
        sa.Column("catalogue_version", sa.String(60), nullable=False),
        sa.Column("feature_version", sa.String(40), nullable=False),
        sa.Column("top_k", sa.Integer(), nullable=False),
        sa.Column("weights", document, nullable=False),
        sa.Column("inputs", document, nullable=False),
    )
    op.create_index("ix_recommendation_runs_student_id", "recommendation_runs", ["student_id"])
    op.create_table(
        "recommendation_items",
        sa.Column("run_id", sa.Uuid(), sa.ForeignKey("recommendation_runs.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("rank", sa.Integer(), primary_key=True),
        sa.Column("career_profile_id", sa.Uuid(), sa.ForeignKey("career_profiles.id"), nullable=False),
        sa.Column("result", document, nullable=False),
        sa.UniqueConstraint("run_id", "career_profile_id", name="uq_recommendation_run_career"),
    )
    rows = list(career_rows())
    if op.get_context().as_sql:
        cols = [sa.column(key, sa.String() if key == "targets" else careers.c[key].type) for key in rows[0]]
        op.bulk_insert(sa.table("career_profiles", *cols),
                       [dict(row, targets=json.dumps(row["targets"])) for row in rows])
    else:
        op.bulk_insert(careers, rows)
    if op.get_context().dialect.name == "postgresql":
        for table in ("career_profiles", "recommendation_runs", "recommendation_items"):
            op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")


def downgrade() -> None:
    for table in ("recommendation_items", "recommendation_runs", "career_profiles"):
        op.drop_table(table)
