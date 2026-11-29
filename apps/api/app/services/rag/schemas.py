from datetime import date, datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, Field, HttpUrl, StringConstraints, field_validator

from ...profile_schemas import RequestModel

Label = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=160)]
Topic = Literal["career_overview", "education", "skills", "next_step", "stream", "degree", "entrance_exam"]
Stage = Literal["now", "this_term", "before_applying"]
Action = Literal["practice", "reflect", "review_stream", "review_degree", "verify_exam"]


class DocumentInput(RequestModel):
    career_profile_id: UUID
    title: Label
    publisher: Label
    source_url: HttpUrl
    revision: Annotated[int, Field(strict=True, ge=1, le=2147483647)]
    published_on: date | None = None
    verified_on: date
    text: Annotated[str, StringConstraints(min_length=1, max_length=100_000)]

    @field_validator("source_url")
    @classmethod
    def public_source_url(cls, url: HttpUrl) -> HttpUrl:
        if url.scheme != "https" or url.username is not None or url.password is not None:
            raise ValueError("Use a public HTTPS source URL without credentials")
        if len(str(url)) > 2048:
            raise ValueError("Source URL is too long")
        return url


class IngestedDocument(BaseModel):
    id: UUID
    content_hash: str
    chunk_count: int


class Evidence(BaseModel):
    # IDs are server-generated and scoped to the evidence list for a career.
    citation_id: str
    document_id: UUID
    chunk_id: UUID
    title: str
    publisher: str
    source_url: HttpUrl
    revision: int
    published_on: date | None
    verified_on: date
    content_hash: str
    position: int
    similarity: float
    text: str


class CitationChoice(RequestModel):
    citation_id: str
    topic: Topic


class CareerChoices(RequestModel):
    career_id: str
    citations: list[CitationChoice]
    roadmap: list["ActionChoice"]


class ActionChoice(RequestModel):
    stage: Stage
    action: Action
    citation_id: str | None


class ModelChoices(RequestModel):
    careers: list[CareerChoices]


class Citation(CitationChoice):
    evidence: Evidence


class MatchFactor(BaseModel):
    dimension: str
    compatibility: float
    contribution: float


class ProfileObservation(BaseModel):
    dimension: str
    feature: str
    student_value: float
    demonstration_target: float


class RoadmapStep(BaseModel):
    stage: Stage
    action: Action
    description: str
    citation_id: str | None


class CareerExplanation(BaseModel):
    career_id: str
    title: str
    rank: int
    compatibility: float
    coverage: float
    missing_dimensions: list[str]
    match_factors: list[MatchFactor]
    status: Literal["grounded", "insufficient_evidence", "review_required"]
    citations: list[Citation]
    school_class: int | None = None
    suitability: str | None = None
    strengths: list[ProfileObservation] = Field(default_factory=list)
    skill_gaps: list[ProfileObservation] = Field(default_factory=list)
    roadmap: list[RoadmapStep] = Field(default_factory=list)
    uncertainties: list[str] = Field(default_factory=list)


class ReportSummary(BaseModel):
    id: UUID
    run_id: UUID
    created_at: datetime
    prompt_version: str
    explanation_model: str | None


class Report(ReportSummary):
    algorithm_version: str
    catalogue_version: str
    embedding_model: str
    embedding_dimensions: int
    minimum_similarity: float
    careers: list[CareerExplanation]
