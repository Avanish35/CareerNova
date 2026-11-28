from datetime import datetime, timedelta, timezone
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, StrictInt
from sqlalchemy import select

from .assessment_models import AssessmentAttempt, AssessmentDefinition
from .assessment_scoring import SCORING_VERSION, score_assessment
from .feature_service import refresh_features
from .profile_routes import Database, Subject, no_store, require_profile_consent, require_user
from .profile_schemas import RequestModel

router = APIRouter(prefix="/api/v1", dependencies=[Depends(no_store)])


class DefinitionSummary(BaseModel):
    id: UUID
    kind: str
    difficulty: str
    title: str
    version: str
    time_limit_seconds: int | None
    question_count: int
    attempt_id: UUID | None = None
    completed: bool = False


class QuestionOutput(BaseModel):
    id: str
    prompt: str
    options: list[str]


class DefinitionOutput(DefinitionSummary):
    questions: list[QuestionOutput]


class Score(BaseModel):
    raw: int
    minimum: int
    maximum: int
    normalized: float


class AttemptOutput(BaseModel):
    id: UUID
    definition: DefinitionOutput
    started_at: datetime
    deadline_at: datetime | None
    completed_at: datetime | None
    answers: dict[str, int]
    scores: dict[str, Score] | None
    scoring_version: str | None


class Start(RequestModel):
    assessment_id: UUID


class Responses(RequestModel):
    answers: dict[str, StrictInt]


def student_access(database: Database, subject: Subject) -> None:
    require_user(database, subject, "student", lock=True)
    require_profile_consent(database, subject)


def summary(definition: AssessmentDefinition, attempt: AssessmentAttempt | None = None) -> DefinitionSummary:
    return DefinitionSummary(
        id=definition.id, kind=definition.kind, difficulty=definition.difficulty,
        title=definition.title, version=definition.version, time_limit_seconds=definition.time_limit_seconds,
        question_count=len(definition.questions), attempt_id=attempt.id if attempt else None,
        completed=attempt is not None and attempt.completed_at is not None,
    )


def public_definition(definition: AssessmentDefinition, attempt: AssessmentAttempt | None = None) -> DefinitionOutput:
    return DefinitionOutput(**summary(definition, attempt).model_dump(),
                            questions=[QuestionOutput.model_validate(question) for question in definition.questions])


def utc(date: datetime | None) -> datetime | None:
    return date.replace(tzinfo=timezone.utc) if date and date.tzinfo is None else date


def attempt_output(database: Database, attempt: AssessmentAttempt) -> AttemptOutput:
    return AttemptOutput(
        id=attempt.id, definition=public_definition(database.get(AssessmentDefinition, attempt.definition_id), attempt),
        started_at=utc(attempt.started_at), deadline_at=utc(attempt.deadline_at),
        completed_at=utc(attempt.completed_at), answers=attempt.answers, scores=attempt.scores,
        scoring_version=attempt.scoring_version,
    )


def find_definition(database: Database, assessment_id: UUID) -> AssessmentDefinition:
    definition = database.get(AssessmentDefinition, assessment_id)
    if definition is None:
        raise HTTPException(404, "Assessment not found")
    return definition


def owned_attempt(database: Database, subject: Subject, attempt_id: UUID) -> AssessmentAttempt:
    student_access(database, subject)
    attempt = database.get(AssessmentAttempt, attempt_id)
    if attempt is None or attempt.user_id != subject:
        raise HTTPException(404, "Attempt not found")
    return attempt


def timed_out(attempt: AssessmentAttempt, now: datetime) -> bool:
    return attempt.deadline_at is not None and now >= utc(attempt.deadline_at)


@router.get("/assessments", response_model=list[DefinitionSummary])
def list_assessments(subject: Subject, database: Database) -> list[DefinitionSummary]:
    student_access(database, subject)
    latest = {}
    for definition in database.scalars(select(AssessmentDefinition).order_by(AssessmentDefinition.release)):
        latest[definition.kind, definition.difficulty] = definition
    attempts = database.execute(
        select(AssessmentDefinition, AssessmentAttempt).join(AssessmentAttempt)
        .where(AssessmentAttempt.user_id == subject)
        .order_by(AssessmentAttempt.started_at, AssessmentAttempt.id)
    )
    drafts = {}
    completed = {}
    for definition, attempt in attempts:
        key = definition.kind, definition.difficulty
        if attempt.completed_at is None:
            drafts[key] = definition, attempt
        else:
            completed[key] = attempt
    return [
        summary(*drafts[key]) if key in drafts else summary(definition, completed.get(key))
        for key, definition in sorted(latest.items())
    ]


@router.get("/assessments/{assessment_id}", response_model=DefinitionOutput)
def read_assessment(assessment_id: UUID, subject: Subject, database: Database) -> DefinitionOutput:
    student_access(database, subject)
    return public_definition(find_definition(database, assessment_id))


@router.post("/attempts", response_model=AttemptOutput)
def start_attempt(payload: Start, subject: Subject, database: Database) -> AttemptOutput:
    student_access(database, subject)
    definition = find_definition(database, payload.assessment_id)
    existing = database.scalar(
        select(AssessmentAttempt).join(AssessmentDefinition)
        .where(AssessmentAttempt.user_id == subject, AssessmentAttempt.completed_at.is_(None),
               AssessmentDefinition.kind == definition.kind, AssessmentDefinition.difficulty == definition.difficulty)
        .order_by(AssessmentAttempt.started_at.desc(), AssessmentAttempt.id.desc()).limit(1)
    )
    if existing:
        return attempt_output(database, existing)
    latest = database.scalar(select(AssessmentDefinition.release).where(
        AssessmentDefinition.kind == definition.kind, AssessmentDefinition.difficulty == definition.difficulty,
    ).order_by(AssessmentDefinition.release.desc()).limit(1))
    if definition.release != latest:
        raise HTTPException(409, "Reload the assessment catalogue to start the current version")
    now = datetime.now(timezone.utc)
    deadline = now + timedelta(seconds=definition.time_limit_seconds) if definition.time_limit_seconds else None
    attempt = AssessmentAttempt(user_id=subject, definition_id=definition.id, answers={},
                                started_at=now, deadline_at=deadline)
    database.add(attempt)
    database.flush()
    response = attempt_output(database, attempt)
    database.commit()
    return response


@router.get("/attempts/{attempt_id}", response_model=AttemptOutput)
def read_attempt(attempt_id: UUID, subject: Subject, database: Database) -> AttemptOutput:
    return attempt_output(database, owned_attempt(database, subject, attempt_id))


@router.patch("/attempts/{attempt_id}/answers", response_model=AttemptOutput)
def save_answers(attempt_id: UUID, payload: Responses, subject: Subject, database: Database) -> AttemptOutput:
    attempt = owned_attempt(database, subject, attempt_id)
    if attempt.completed_at is not None or timed_out(attempt, datetime.now(timezone.utc)):
        raise HTTPException(409, "This attempt is closed for new answers")
    definition = database.get(AssessmentDefinition, attempt.definition_id)
    questions = {question["id"]: question for question in definition.questions}
    if not payload.answers or any(
        key not in questions or not 1 <= value <= len(questions[key]["options"])
        for key, value in payload.answers.items()
    ):
        raise HTTPException(422, "Choose a valid option for each question in this version")
    attempt.answers = {**attempt.answers, **payload.answers}
    response = attempt_output(database, attempt)
    database.commit()
    return response


@router.post("/attempts/{attempt_id}/submit", response_model=AttemptOutput)
def submit_attempt(attempt_id: UUID, subject: Subject, database: Database) -> AttemptOutput:
    attempt = owned_attempt(database, subject, attempt_id)
    if attempt.completed_at is None:
        definition = database.get(AssessmentDefinition, attempt.definition_id)
        now = datetime.now(timezone.utc)
        answered = len(attempt.answers) == len(definition.questions)
        if not answered and not (definition.kind == "aptitude" and timed_out(attempt, now)):
            raise HTTPException(409, "Answer every question before submitting")
        attempt.scores = score_assessment(definition.kind, definition.questions, attempt.answers)
        attempt.scoring_version = SCORING_VERSION
        attempt.completed_at = now
        refresh_features(database, subject)
    response = attempt_output(database, attempt)
    database.commit()
    return response


@router.get("/attempts/{attempt_id}/results", response_model=AttemptOutput)
def read_results(attempt_id: UUID, subject: Subject, database: Database) -> AttemptOutput:
    attempt = owned_attempt(database, subject, attempt_id)
    if attempt.completed_at is None:
        raise HTTPException(409, "Submit the assessment to view results")
    return attempt_output(database, attempt)
