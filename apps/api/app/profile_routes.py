from collections.abc import Iterator
from datetime import datetime, timezone
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session, selectinload

from .auth import authenticated_subject
from .feature_service import refresh_features
from .models import AcademicRecord, ConsentRecord, StudentProfile, User
from .profile_schemas import Account, ConsentStatus, GuardianConsent, ProfileInput, ProfileOutput, StudentConsent

POLICY_VERSION = "2026-11-v1"


def no_store(response: Response) -> None:
    response.headers["Cache-Control"] = "no-store"


router = APIRouter(prefix="/api/v1", dependencies=[Depends(no_store)])


def database_session(request: Request) -> Iterator[Session]:
    with Session(request.app.state.engine) as session:
        try:
            yield session
        except SQLAlchemyError:
            raise HTTPException(503, "Profile storage unavailable") from None


Subject = Annotated[UUID, Depends(authenticated_subject)]
Database = Annotated[Session, Depends(database_session)]


def require_user(database: Session, user_id: UUID, role: str, *, lock: bool = False) -> User:
    user = database.get(User, user_id, with_for_update=lock)
    if user is None or user.role != role:
        raise HTTPException(403, "This action is restricted")
    return user


def consent_status(database: Session, user_id: UUID) -> ConsentStatus:
    records = database.scalars(
        select(ConsentRecord)
        .where(ConsentRecord.user_id == user_id, ConsentRecord.policy_version == POLICY_VERSION)
        .order_by(ConsentRecord.sequence)
    )
    return ConsentStatus(policy_version=POLICY_VERSION, **{record.purpose: record.granted for record in records})


def record_consent(database: Session, user_id: UUID, actor: UUID, purpose: str, granted: bool) -> None:
    latest = database.scalar(select(func.max(ConsentRecord.sequence)).where(ConsentRecord.user_id == user_id))
    database.add(ConsentRecord(
        user_id=user_id, recorded_by=actor, purpose=purpose, granted=granted,
        policy_version=POLICY_VERSION, sequence=(latest or 0) + 1,
    ))
    database.commit()


def require_profile_consent(database: Session, user_id: UUID) -> None:
    status = consent_status(database, user_id)
    if not (status.student_assent and status.guardian_authorisation):
        raise HTTPException(403, "Student assent and guardian authorisation are required")


def find_profile(database: Session, user_id: UUID) -> StudentProfile | None:
    return database.scalar(
        select(StudentProfile)
        .where(StudentProfile.user_id == user_id)
        .options(selectinload(StudentProfile.marks))
    )


@router.post("/me", response_model=Account)
def initialise_account(subject: Subject, database: Database) -> Account:
    user = database.get(User, subject)
    if user is None:
        user = User(id=subject)
        database.add(user)
        try:
            database.commit()
        except IntegrityError:
            database.rollback()
            user = database.get(User, subject)
            if user is None:
                raise
    return Account(id=user.id, role=user.role)


@router.get("/me", response_model=Account)
def read_account(subject: Subject, database: Database) -> Account:
    user = database.get(User, subject)
    if user is None:
        raise HTTPException(404, "Account has not been initialised")
    return Account(id=user.id, role=user.role)


@router.get("/me/consent", response_model=ConsentStatus)
def read_consent(subject: Subject, database: Database) -> ConsentStatus:
    require_user(database, subject, "student")
    return consent_status(database, subject)


@router.post("/me/consent", response_model=ConsentStatus)
def write_consent(payload: StudentConsent, subject: Subject, database: Database) -> ConsentStatus:
    require_user(database, subject, "student", lock=True)
    record_consent(database, subject, subject, payload.purpose, payload.granted)
    return consent_status(database, subject)


@router.post("/admin/students/{student_id}/guardian-consent", response_model=ConsentStatus)
def record_guardian_authorisation(
    student_id: UUID, payload: GuardianConsent, subject: Subject, database: Database,
) -> ConsentStatus:
    require_user(database, subject, "administrator")
    require_user(database, student_id, "student", lock=True)
    record_consent(database, student_id, subject, "guardian_authorisation", payload.granted)
    return consent_status(database, student_id)


@router.get("/me/profile", response_model=ProfileOutput)
def read_profile(subject: Subject, database: Database) -> ProfileOutput:
    require_user(database, subject, "student", lock=True)
    require_profile_consent(database, subject)
    profile = find_profile(database, subject)
    if profile is None:
        raise HTTPException(404, "Student profile has not been created")
    return ProfileOutput.model_validate(profile, from_attributes=True)


@router.put("/me/profile", response_model=ProfileOutput)
def save_profile(payload: ProfileInput, subject: Subject, database: Database) -> ProfileOutput:
    require_user(database, subject, "student", lock=True)
    require_profile_consent(database, subject)
    profile = find_profile(database, subject)
    if profile is None:
        profile = StudentProfile(user_id=subject)
        database.add(profile)
    else:
        profile.marks.clear()
        database.flush()
    profile.grade = payload.grade
    profile.board = payload.board
    profile.stream = payload.stream
    profile.interests = payload.interests
    profile.updated_at = datetime.now(timezone.utc)
    profile.marks = [
        AcademicRecord(**record.model_dump(), subject_key=record.subject.casefold())
        for record in sorted(payload.marks, key=lambda record: record.subject.casefold())
    ]
    result = ProfileOutput.model_validate(profile, from_attributes=True)
    refresh_features(database, subject)
    database.commit()
    return result


@router.get("/counsellor/access")
def counsellor_access(subject: Subject, database: Database) -> dict[str, str]:
    user = require_user(database, subject, "counsellor")
    return {"role": user.role}


@router.get("/admin/access")
def administrator_access(subject: Subject, database: Database) -> dict[str, str]:
    user = require_user(database, subject, "administrator")
    return {"role": user.role}
