from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from .assessment_models import AssessmentAttempt, AssessmentDefinition, StudentFeatures
from .assessment_scoring import DIMENSIONS, academic_ratio
from .models import AcademicRecord, StudentProfile
from .riasec_models import Attempt as RiasecAttempt
from .riasec_models import Instrument as RiasecInstrument

FEATURE_VERSION = "student-features-v1"
FEATURE_KINDS = ("riasec", *DIMENSIONS, "academics")


def refresh_features(database: Session, subject: UUID) -> StudentFeatures:
    database.flush()
    features: dict = dict.fromkeys(FEATURE_KINDS)
    raw: dict = {}
    sources: dict = {}
    riasec = database.execute(
        select(RiasecAttempt, RiasecInstrument.version).join(RiasecInstrument)
        .where(RiasecAttempt.user_id == subject, RiasecAttempt.completed_at.is_not(None))
        .order_by(RiasecAttempt.completed_at.desc(), RiasecAttempt.id.desc()).limit(1)
    ).first()
    if riasec:
        attempt, version = riasec
        features["riasec"] = {key: round(value["normalized"] / 100, 6) for key, value in attempt.scores.items()}
        raw["riasec"] = attempt.scores
        sources["riasec"] = {"version": version, "scoring_version": attempt.scoring_version, "attempt_id": str(attempt.id)}

    for kind in DIMENSIONS:
        latest = database.execute(
            select(AssessmentAttempt, AssessmentDefinition.version, AssessmentDefinition.difficulty)
            .join(AssessmentDefinition)
            .where(AssessmentAttempt.user_id == subject, AssessmentDefinition.kind == kind,
                   AssessmentAttempt.completed_at.is_not(None))
            .order_by(AssessmentAttempt.completed_at.desc(), AssessmentAttempt.id.desc()).limit(1)
        ).first()
        if latest:
            attempt, version, difficulty = latest
            features[kind] = {key: value["normalized"] for key, value in attempt.scores.items()}
            raw[kind] = attempt.scores
            sources[kind] = {"version": version, "scoring_version": attempt.scoring_version,
                             "attempt_id": str(attempt.id), "difficulty": difficulty}

    profile = database.scalar(select(StudentProfile).where(StudentProfile.user_id == subject))
    if profile:
        records = list(database.scalars(select(AcademicRecord).where(AcademicRecord.profile_id == profile.id)
                                        .order_by(AcademicRecord.subject_key)))
        if records:
            features["academics"] = {record.subject_key: academic_ratio(record.marks, record.maximum_marks)
                                     for record in records}
            raw["academics"] = {record.subject_key: {"subject": record.subject, "marks": format(record.marks, ".2f"),
                                                    "maximum_marks": format(record.maximum_marks, ".2f")} for record in records}
            sources["academics"] = {"version": "marks-ratio-v1", "grade": profile.grade, "board": profile.board}

    missing = [kind for kind in FEATURE_KINDS if features[kind] is None]
    current = database.get(StudentFeatures, subject)
    if current and (current.version, current.features, current.raw, current.sources, current.missing) == (
        FEATURE_VERSION, features, raw, sources, missing,
    ):
        return current
    if current is None:
        current = StudentFeatures(student_id=subject)
        database.add(current)
    current.version = FEATURE_VERSION
    current.generated_at = datetime.now(timezone.utc)
    current.features = features
    current.raw = raw
    current.sources = sources
    current.missing = missing
    database.flush()
    return current
