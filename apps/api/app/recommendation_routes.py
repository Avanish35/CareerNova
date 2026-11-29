from datetime import datetime, timezone
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import select

from .assessment_routes import student_access
from .dashboard_models import CatalogueRelease
from .feature_service import refresh_features
from .models import StudentProfile
from .profile_routes import Database, Subject, no_store
from .profile_schemas import RequestModel
from .recommendation_engine import (
    ALGORITHM_VERSION, SUPPORTED_FEATURE_VERSION, WEIGHTS_VERSION,
    Candidate, normalize_features, rank_careers, resolve_weights,
)
from .recommendation_models import CareerProfile, RecommendationItem, RecommendationRun

CATALOGUE_VERSION = "careernova-demo-careers-v1"
Group = Literal["riasec", "personality", "aptitude", "emotional_intelligence", "academics"]
Weight = Annotated[float, Field(strict=True, ge=0, le=1, allow_inf_nan=False)]


def active_catalogue(database: Database) -> str:
    return database.scalar(select(CatalogueRelease.version).order_by(
        CatalogueRelease.created_at.desc(), CatalogueRelease.version.desc(),
    ).limit(1)) or CATALOGUE_VERSION

router = APIRouter(prefix="/api/v1/recommendations", dependencies=[Depends(no_store)])


class StartRun(RequestModel):
    top_k: Annotated[int, Field(strict=True, ge=1, le=50)] = 5
    weights: dict[Group, Weight] = Field(default_factory=dict)


class FeatureEvidence(BaseModel):
    student: float
    target: float
    compatibility: float


class DimensionEvidence(BaseModel):
    method: Literal["preference_similarity", "target_attainment"]
    score: float | None
    coverage: float
    configured_weight: float
    effective_weight: float
    contribution: float | None
    missing_features: list[str]
    features: dict[str, FeatureEvidence]


class RankedCareer(BaseModel):
    career_id: str
    title: str
    description: str
    rank: int
    compatibility: float
    coverage: float
    missing_dimensions: list[str]
    dimensions: dict[str, DimensionEvidence]


class RunSummary(BaseModel):
    id: UUID
    created_at: datetime
    algorithm_version: str
    weights_version: str
    catalogue_version: str
    feature_version: str
    top_k: int
    weights: dict[str, float]


class RunOutput(RunSummary):
    demonstration_catalogue: bool = True
    inputs: dict
    results: list[RankedCareer]


def run_summary(run: RecommendationRun) -> RunSummary:
    summary = RunSummary.model_validate(run, from_attributes=True)
    if summary.created_at.tzinfo is None:
        summary.created_at = summary.created_at.replace(tzinfo=timezone.utc)
    return summary


def run_output(run: RecommendationRun, results: list[dict]) -> RunOutput:
    return RunOutput(**run_summary(run).model_dump(), inputs=run.inputs, results=results)


@router.post("/runs", response_model=RunOutput, status_code=201)
def create_run(payload: StartRun, subject: Subject, database: Database) -> RunOutput:
    student_access(database, subject)
    try:
        weights = resolve_weights(payload.weights)
    except ValueError as error:
        raise HTTPException(422, str(error)) from None

    snapshot = refresh_features(database, subject)
    if snapshot.version != SUPPORTED_FEATURE_VERSION:
        raise HTTPException(409, "This feature version is unsupported")
    try:
        features = normalize_features(snapshot.features)
    except ValueError:
        raise HTTPException(409, "Saved student features use an unsupported format") from None

    catalogue = active_catalogue(database)
    profiles = database.scalars(select(CareerProfile).where(CareerProfile.catalogue_version == catalogue)).all()
    if not profiles:
        raise HTTPException(503, "The career catalogue is unavailable")
    candidates = [Candidate(row.key, row.title, row.description, row.targets) for row in profiles]
    results = rank_careers(candidates, features, weights, payload.top_k)
    if not results:
        raise HTTPException(409, "Complete an assessment or add a matching subject for a weighted dimension")

    run = RecommendationRun(
        student_id=subject, algorithm_version=ALGORITHM_VERSION, weights_version=WEIGHTS_VERSION,
        catalogue_version=catalogue, feature_version=snapshot.version, top_k=payload.top_k,
        weights=weights, inputs={
            "features": features, "sources": snapshot.sources, "missing_dimensions": snapshot.missing,
            "weight_overrides": payload.weights,
            "school_class": database.scalar(select(StudentProfile.grade).where(StudentProfile.user_id == subject)),
        },
    )
    database.add(run)
    database.flush()
    profile_ids = {row.key: row.id for row in profiles}
    database.add_all([
        RecommendationItem(run_id=run.id, rank=result["rank"], career_profile_id=profile_ids[result["career_id"]],
                           result=result)
        for result in results
    ])
    output = run_output(run, results)
    database.commit()
    return output


@router.get("/runs", response_model=list[RunSummary])
def list_runs(
    subject: Subject, database: Database,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[RunSummary]:
    student_access(database, subject)
    runs = database.scalars(
        select(RecommendationRun).where(RecommendationRun.student_id == subject)
        .order_by(RecommendationRun.created_at.desc(), RecommendationRun.id.desc()).offset(offset).limit(limit)
    )
    return [run_summary(run) for run in runs]


@router.get("/runs/{run_id}", response_model=RunOutput)
def read_run(run_id: UUID, subject: Subject, database: Database) -> RunOutput:
    student_access(database, subject)
    run = database.scalar(select(RecommendationRun).where(
        RecommendationRun.id == run_id, RecommendationRun.student_id == subject,
    ))
    if run is None:
        raise HTTPException(404, "Recommendation run not found")
    results = list(database.scalars(
        select(RecommendationItem.result).where(RecommendationItem.run_id == run.id).order_by(RecommendationItem.rank)
    ))
    return run_output(run, results)
