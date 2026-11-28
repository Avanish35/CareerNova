from datetime import datetime, timezone
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field
from sqlalchemy import select

from .assessment_routes import student_access
from .assessment_scoring import academic_ratio
from .feature_service import refresh_features
from .models import AcademicRecord, StudentProfile
from .profile_routes import Database, Subject, no_store
from .profile_schemas import RequestModel, ShortText, SubjectMark

router = APIRouter(prefix="/api/v1", dependencies=[Depends(no_store)])


class AcademicOutput(SubjectMark):
    id: UUID
    normalized: float


class AcademicSummary(BaseModel):
    grade: int | None = None
    board: str | None = None
    records: list[AcademicOutput]


class AcademicSettings(RequestModel):
    grade: Annotated[int, Field(strict=True, ge=9, le=12)]
    board: ShortText


class FeatureOutput(BaseModel):
    student_id: UUID
    version: str
    generated_at: datetime
    features: dict[str, dict[str, float] | None]
    raw: dict
    sources: dict
    missing: list[str]


def student_profile(database: Database, subject: Subject) -> StudentProfile | None:
    student_access(database, subject)
    return database.scalar(select(StudentProfile).where(StudentProfile.user_id == subject))


def academic_output(record: AcademicRecord) -> AcademicOutput:
    return AcademicOutput(id=record.id, subject=record.subject, marks=record.marks,
                          maximum_marks=record.maximum_marks,
                          normalized=academic_ratio(record.marks, record.maximum_marks))


def owned_record(database: Database, subject: Subject, record_id: UUID) -> tuple[StudentProfile, AcademicRecord]:
    profile = student_profile(database, subject)
    record = database.get(AcademicRecord, record_id)
    if profile is None or record is None or record.profile_id != profile.id:
        raise HTTPException(404, "Academic record not found")
    return profile, record


def check_unique(database: Database, profile: StudentProfile, payload: SubjectMark, record_id: UUID | None = None) -> None:
    existing = database.scalar(select(AcademicRecord.id).where(
        AcademicRecord.profile_id == profile.id, AcademicRecord.subject_key == payload.subject.casefold(),
    ))
    if existing is not None and existing != record_id:
        raise HTTPException(409, "This subject already has a record")


def persist(database: Database, profile: StudentProfile, subject: Subject) -> None:
    profile.updated_at = datetime.now(timezone.utc)
    refresh_features(database, subject)


@router.get("/academics", response_model=AcademicSummary)
def list_records(subject: Subject, database: Database) -> AcademicSummary:
    profile = student_profile(database, subject)
    if profile is None:
        return AcademicSummary(records=[])
    return AcademicSummary(grade=profile.grade, board=profile.board, records=[academic_output(r) for r in profile.marks])


@router.patch("/academics", response_model=AcademicSummary)
def save_settings(payload: AcademicSettings, subject: Subject, database: Database) -> AcademicSummary:
    profile = student_profile(database, subject)
    if profile is None:
        profile = StudentProfile(user_id=subject, interests=[])
        database.add(profile)
    profile.grade, profile.board = payload.grade, payload.board
    if profile.grade < 11:
        profile.stream = None
    persist(database, profile, subject)
    response = AcademicSummary(grade=profile.grade, board=profile.board,
                               records=[academic_output(record) for record in profile.marks])
    database.commit()
    return response


@router.post("/academics", response_model=AcademicOutput, status_code=201)
def add_record(payload: SubjectMark, subject: Subject, database: Database) -> AcademicOutput:
    profile = student_profile(database, subject)
    if profile is None:
        raise HTTPException(409, "Save your class and board before adding marks")
    if len(profile.marks) >= 20:
        raise HTTPException(409, "A profile supports at most 20 subjects")
    check_unique(database, profile, payload)
    record = AcademicRecord(profile_id=profile.id, subject_key=payload.subject.casefold(), **payload.model_dump())
    database.add(record)
    persist(database, profile, subject)
    response = academic_output(record)
    database.commit()
    return response


@router.patch("/academics/{record_id}", response_model=AcademicOutput)
def change_record(record_id: UUID, payload: SubjectMark, subject: Subject, database: Database) -> AcademicOutput:
    profile, record = owned_record(database, subject, record_id)
    check_unique(database, profile, payload, record.id)
    record.subject, record.subject_key = payload.subject, payload.subject.casefold()
    record.marks, record.maximum_marks = payload.marks, payload.maximum_marks
    persist(database, profile, subject)
    response = academic_output(record)
    database.commit()
    return response


@router.delete("/academics/{record_id}", status_code=204)
def delete_record(record_id: UUID, subject: Subject, database: Database) -> Response:
    profile, record = owned_record(database, subject, record_id)
    database.delete(record)
    persist(database, profile, subject)
    database.commit()
    return Response(status_code=204, headers={"Cache-Control": "no-store"})


@router.get("/students/me/features", response_model=FeatureOutput)
def read_features(subject: Subject, database: Database) -> FeatureOutput:
    student_access(database, subject)
    current = refresh_features(database, subject)
    response = FeatureOutput.model_validate(current, from_attributes=True)
    if response.generated_at.tzinfo is None:
        response.generated_at = response.generated_at.replace(tzinfo=timezone.utc)
    database.commit()
    return response
