from datetime import datetime, timezone
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from .feature_service import refresh_features

from .profile_routes import Database, Subject, no_store, require_profile_consent, require_user
from .profile_schemas import RequestModel
from .riasec_models import Answer, Attempt, Instrument, Question
from .riasec_scoring import DIMENSIONS, SCORING_VERSION, score_riasec

router = APIRouter(prefix="/api/v1/riasec", dependencies=[Depends(no_store)])


class Item(BaseModel):
    id: UUID
    prompt: str
    demonstration: bool


class DimensionScore(BaseModel):
    raw: int
    count: int
    normalized: float


class Assessment(BaseModel):
    title: str
    version: str
    demonstration: bool
    attribution: str
    source_url: str
    license_url: str
    questions: list[Item]
    attempt_id: UUID | None
    answers: dict[UUID, int]
    scores: dict[str, DimensionScore] | None
    scoring_version: str | None


class Rating(RequestModel):
    rating: Annotated[int, Field(strict=True, ge=1, le=5)]


def require_student(database: Database, subject: Subject) -> None:
    require_user(database, subject, "student", lock=True)
    require_profile_consent(database, subject)


def questions_for(database: Database, instrument_id: UUID) -> list[Question]:
    questions = list(database.scalars(
        select(Question).where(Question.instrument_id == instrument_id).order_by(Question.position)
    ))
    if {question.dimension for question in questions} != DIMENSIONS.keys():
        raise HTTPException(503, "The RIASEC question bank is incomplete")
    return questions


def current_assessment(database: Database, subject: Subject, *, start: bool = False) -> Assessment:
    # Resume a draft on its pinned version. Otherwise select the latest release.
    attempt = database.scalar(
        select(Attempt).join(Instrument)
        .where(Attempt.user_id == subject, Attempt.completed_at.is_(None))
        .order_by(Instrument.release.desc()).limit(1)
    )
    instrument = database.get(Instrument, attempt.instrument_id) if attempt else database.scalar(
        select(Instrument).order_by(Instrument.release.desc()).limit(1)
    )
    if instrument is None:
        raise HTTPException(503, "The RIASEC question bank is unavailable")
    questions = questions_for(database, instrument.id)
    if attempt is None:
        attempt = database.scalar(select(Attempt).where(
            Attempt.user_id == subject, Attempt.instrument_id == instrument.id,
        ))
    if attempt is None and start:
        attempt = Attempt(user_id=subject, instrument_id=instrument.id)
        database.add(attempt)
        database.flush()
    return snapshot(database, instrument, questions, attempt)


def saved_ratings(database: Database, attempt_id: UUID) -> dict[UUID, int]:
    return dict(database.execute(
        select(Answer.question_id, Answer.rating).where(Answer.attempt_id == attempt_id)
    ).tuples().all())


def snapshot(database: Database, instrument: Instrument, questions: list[Question], attempt: Attempt | None) -> Assessment:
    return Assessment(
        title=instrument.title, version=instrument.version, demonstration=instrument.demonstration,
        attribution=instrument.attribution, source_url=instrument.source_url, license_url=instrument.license_url,
        questions=[Item.model_validate(question, from_attributes=True) for question in questions],
        attempt_id=attempt.id if attempt else None,
        answers=saved_ratings(database, attempt.id) if attempt else {},
        scores=attempt.scores if attempt else None,
        scoring_version=attempt.scoring_version if attempt else None,
    )


def owned_attempt(database: Database, subject: Subject, attempt_id: UUID) -> Attempt:
    require_student(database, subject)
    attempt = database.get(Attempt, attempt_id)
    if attempt is None or attempt.user_id != subject:
        raise HTTPException(404, "Assessment attempt not found")
    return attempt


@router.get("", response_model=Assessment)
def read_current(subject: Subject, database: Database) -> Assessment:
    require_student(database, subject)
    return current_assessment(database, subject)


@router.post("/attempts", response_model=Assessment)
def start_attempt(subject: Subject, database: Database) -> Assessment:
    require_student(database, subject)
    result = current_assessment(database, subject, start=True)
    database.commit()
    return result


@router.get("/attempts/{attempt_id}", response_model=Assessment)
def read_attempt(attempt_id: UUID, subject: Subject, database: Database) -> Assessment:
    attempt = owned_attempt(database, subject, attempt_id)
    return snapshot(database, database.get(Instrument, attempt.instrument_id),
                    questions_for(database, attempt.instrument_id), attempt)


@router.put("/attempts/{attempt_id}/answers/{question_id}", response_model=Rating)
def save_answer(attempt_id: UUID, question_id: UUID, payload: Rating, subject: Subject, database: Database) -> Rating:
    attempt = owned_attempt(database, subject, attempt_id)
    if attempt.completed_at is not None:
        raise HTTPException(409, "This assessment was already submitted")
    question = database.get(Question, question_id)
    if question is None or question.instrument_id != attempt.instrument_id:
        raise HTTPException(404, "Question not found in this version")
    answer = database.get(Answer, (attempt_id, question_id))
    if answer is None:
        database.add(Answer(attempt_id=attempt_id, question_id=question_id, rating=payload.rating))
    else:
        answer.rating = payload.rating
    database.commit()
    return payload


@router.post("/attempts/{attempt_id}/submit", response_model=Assessment)
def submit_attempt(attempt_id: UUID, subject: Subject, database: Database) -> Assessment:
    attempt = owned_attempt(database, subject, attempt_id)
    questions = questions_for(database, attempt.instrument_id)
    if attempt.completed_at is None:
        ratings = saved_ratings(database, attempt.id)
        if ratings.keys() != {question.id for question in questions}:
            raise HTTPException(409, "Answer every question before submitting")
        attempt.scores = score_riasec({question.id: question.dimension for question in questions}, ratings)
        attempt.scoring_version = SCORING_VERSION
        attempt.completed_at = datetime.now(timezone.utc)
        refresh_features(database, subject)
    result = snapshot(database, database.get(Instrument, attempt.instrument_id), questions, attempt)
    database.commit()
    return result
