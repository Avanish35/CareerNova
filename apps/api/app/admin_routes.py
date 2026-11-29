from datetime import datetime, timezone
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, HttpUrl, StringConstraints, model_validator
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from .assessment_models import AssessmentDefinition
from .assessment_scoring import DIMENSIONS
from .dashboard_models import CatalogueRelease
from .profile_routes import Database, Subject, no_store, require_user
from .profile_schemas import RequestModel
from .recommendation_engine import FEATURE_KEYS, normalize_features
from .recommendation_models import CareerProfile
from .recommendation_routes import active_catalogue
from .riasec_models import Instrument, Question
from .services.rag.models import CareerDocument

router = APIRouter(prefix="/api/v1/admin", dependencies=[Depends(no_store)])
Slug = Annotated[str, StringConstraints(min_length=1, max_length=40, pattern=r"^[a-z0-9][a-z0-9-]*$")]
Title = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
Prompt = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=400)]


class CareerInput(RequestModel):
    key: Slug
    title: Title
    description: Prompt
    targets: dict[str, dict[str, Annotated[float, Field(strict=True, ge=0, le=1, allow_inf_nan=False)]]]

    @model_validator(mode="after")
    def check_targets(self):
        canonical = normalize_features(self.targets)
        if set(canonical) != {*FEATURE_KEYS, "academics"}:
            raise ValueError("Provide targets for all five dimensions")
        if any(set(canonical[key]) != set(required) for key, required in FEATURE_KEYS.items()):
            raise ValueError("Provide all expected feature targets")
        self.targets = canonical
        return self


class CatalogueInput(RequestModel):
    version: Slug
    careers: Annotated[list[CareerInput], Field(min_length=1, max_length=100)]


class AdminQuestion(RequestModel):
    id: Slug
    prompt: Prompt
    dimension: str
    options: Annotated[list[Title], Field(min_length=2, max_length=10)]
    correct: int | None = None
    reverse: bool = False


class DefinitionInput(RequestModel):
    kind: Literal["personality", "aptitude", "emotional_intelligence"]
    difficulty: Slug
    version: Slug
    title: Title
    time_limit_seconds: Annotated[int, Field(strict=True, ge=30, le=7200)] | None = None
    questions: Annotated[list[AdminQuestion], Field(min_length=4, max_length=100)]

    @model_validator(mode="after")
    def validate_bank(self):
        if len({item.id for item in self.questions}) != len(self.questions):
            raise ValueError("Question IDs must be unique")
        if {item.dimension for item in self.questions} != set(DIMENSIONS[self.kind]):
            raise ValueError("The question bank must cover each expected dimension")
        if self.kind != "aptitude" and self.time_limit_seconds is not None:
            raise ValueError("Only aptitude assessments support a timer")
        for item in self.questions:
            if len({option.casefold() for option in item.options}) != len(item.options):
                raise ValueError("Options must be distinct")
            if self.kind == "aptitude":
                if item.correct is None or not 1 <= item.correct <= len(item.options) or item.reverse:
                    raise ValueError("Aptitude questions require a valid answer key")
            elif len(item.options) != 5 or item.correct is not None:
                raise ValueError("Preference questions require five options and no answer key")
        return self


class InterestQuestion(RequestModel):
    prompt: Prompt
    dimension: Literal["R", "I", "A", "S", "E", "C"]
    demonstration: bool


class InterestInput(RequestModel):
    version: Slug
    title: Title
    demonstration: bool
    attribution: Prompt
    source_url: HttpUrl
    license_url: HttpUrl
    questions: Annotated[list[InterestQuestion], Field(min_length=6, max_length=100)]

    @model_validator(mode="after")
    def validate_bank(self):
        if {item.dimension for item in self.questions} != set("RIASEC"):
            raise ValueError("RIASEC requires all six interest dimensions")
        if any(item.demonstration for item in self.questions) and not self.demonstration:
            raise ValueError("A bank with demonstration items requires the demonstration label")
        return self


class DocumentSummary(BaseModel):
    id: UUID
    career_profile_id: UUID
    title: str
    publisher: str
    source_url: HttpUrl
    revision: int
    withdrawn_at: datetime | None


@router.get("/catalogue", response_model=CatalogueInput)
def get_catalogue(subject: Subject, database: Database) -> CatalogueInput:
    require_user(database, subject, "administrator")
    version = active_catalogue(database)
    rows = database.scalars(select(CareerProfile).where(CareerProfile.catalogue_version == version).order_by(CareerProfile.key))
    return CatalogueInput(version=version, careers=[
        CareerInput(key=row.key, title=row.title, description=row.description, targets=row.targets) for row in rows
    ])


@router.post("/catalogue", status_code=201)
def publish_catalogue(payload: CatalogueInput, subject: Subject, database: Database) -> dict[str, str]:
    require_user(database, subject, "administrator")
    if len({career.key for career in payload.careers}) != len(payload.careers):
        raise HTTPException(422, "Career keys must be unique")
    if database.scalar(select(CareerProfile.id).where(CareerProfile.catalogue_version == payload.version).limit(1)):
        raise HTTPException(409, "This catalogue version already exists")
    database.add(CatalogueRelease(version=payload.version, created_at=datetime.now(timezone.utc)))
    database.add_all([CareerProfile(catalogue_version=payload.version, **career.model_dump()) for career in payload.careers])
    try:
        database.commit()
    except IntegrityError:
        raise HTTPException(409, "This catalogue version already exists") from None
    return {"version": payload.version}


@router.get("/assessment-definitions")
def definitions(subject: Subject, database: Database) -> list[dict]:
    require_user(database, subject, "administrator")
    return [
        {name: getattr(row, name) for name in ("kind", "version", "title", "difficulty", "time_limit_seconds", "questions")}
        for row in database.scalars(select(AssessmentDefinition).order_by(AssessmentDefinition.release.desc()))
    ]


@router.post("/assessment-definitions", status_code=201)
def publish_definition(payload: DefinitionInput, subject: Subject, database: Database) -> dict[str, str]:
    require_user(database, subject, "administrator")
    latest = database.scalar(select(func.max(AssessmentDefinition.release)).where(
        AssessmentDefinition.kind == payload.kind, AssessmentDefinition.difficulty == payload.difficulty,
    ))
    database.add(AssessmentDefinition(release=(latest or 0) + 1, **payload.model_dump()))
    return publish_version(database, payload.version)


def publish_version(database: Database, version: str) -> dict[str, str]:
    try:
        database.commit()
    except IntegrityError:
        raise HTTPException(409, "The assessment version or release already exists. Reload and retry.") from None
    return {"version": version}


@router.get("/riasec-definition")
def interest_definition(subject: Subject, database: Database) -> dict:
    require_user(database, subject, "administrator")
    version = database.scalar(select(Instrument).order_by(Instrument.release.desc()).limit(1))
    if version is None:
        raise HTTPException(404, "RIASEC bank not found")
    questions = database.scalars(select(Question).where(Question.instrument_id == version.id).order_by(Question.position))
    return {**{key: getattr(version, key) for key in ("version", "title", "demonstration", "attribution", "source_url", "license_url")},
            "questions": [{"prompt": row.prompt, "dimension": row.dimension, "demonstration": row.demonstration} for row in questions]}


@router.post("/riasec-definition", status_code=201)
def publish_interest(payload: InterestInput, subject: Subject, database: Database) -> dict[str, str]:
    require_user(database, subject, "administrator")
    latest = database.scalar(select(func.max(Instrument.release)))
    version = Instrument(release=(latest or 0) + 1, **payload.model_dump(mode="json", exclude={"questions"}))
    database.add(version)
    try:
        database.flush()
    except IntegrityError:
        raise HTTPException(409, "The assessment version or release already exists. Reload and retry.") from None
    database.add_all(Question(instrument_id=version.id, position=position, **item.model_dump())
                     for position, item in enumerate(payload.questions, 1))
    return publish_version(database, payload.version)


@router.get("/rag/documents", response_model=list[DocumentSummary])
def documents(subject: Subject, database: Database) -> list[DocumentSummary]:
    require_user(database, subject, "administrator")
    rows = database.scalars(select(CareerDocument).order_by(CareerDocument.created_at.desc(), CareerDocument.id.desc()))
    return [DocumentSummary.model_validate(row, from_attributes=True) for row in rows]


@router.post("/rag/documents/{document_id}/withdraw", response_model=DocumentSummary)
def withdraw_document(document_id: UUID, subject: Subject, database: Database) -> DocumentSummary:
    require_user(database, subject, "administrator")
    row = database.get(CareerDocument, document_id, with_for_update=True)
    if row is None:
        raise HTTPException(404, "Document revision not found")
    if row.withdrawn_at is None:
        row.withdrawn_at = datetime.now(timezone.utc)
    response = DocumentSummary.model_validate(row, from_attributes=True)
    database.commit()
    return response
