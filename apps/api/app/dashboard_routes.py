from datetime import datetime, timezone
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, StringConstraints
from sqlalchemy import select

from .academic_routes import FeatureOutput
from .assessment_routes import student_access
from .dashboard_models import CounsellingAccess, ExpertEvaluation, StudentFeedback
from .feature_service import FEATURE_KINDS, refresh_features
from .models import User
from .profile_routes import (Database, Subject, consent_status, no_store,
                             require_profile_consent, require_user)
from .profile_schemas import RequestModel
from .rag_routes import owned_run, report_summary
from .recommendation_models import CareerProfile, RecommendationItem, RecommendationRun
from .recommendation_routes import RankedCareer, RunSummary, active_catalogue, run_summary
from .services.rag.models import ExplanationReport
from .services.rag.schemas import ReportSummary

router = APIRouter(prefix="/api/v1", dependencies=[Depends(no_store)])
Rating = Annotated[int, Field(strict=True, ge=1, le=5)]
Note = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]


class Assignment(RequestModel):
    assigned: Annotated[bool, Field(strict=True)]
    guardian_approved: Annotated[bool, Field(strict=True)]


class Sharing(RequestModel):
    agreed: Annotated[bool, Field(strict=True)]


class AccessOutput(BaseModel):
    student_id: UUID
    counsellor_id: UUID
    assigned: bool
    guardian_approved: bool
    student_agreed: bool


class EvaluationInput(RequestModel):
    career_id: UUID
    rating: Rating
    rationale: Note


class EvaluationOutput(EvaluationInput):
    updated_at: datetime


class FeedbackInput(RequestModel):
    rating: Rating
    feedback: Note


class FeedbackOutput(FeedbackInput):
    updated_at: datetime


class CareerOption(BaseModel):
    id: UUID
    title: str
    catalogue_version: str


class StudentReview(BaseModel):
    features: FeatureOutput
    careers: list[CareerOption]
    evaluations: list[EvaluationOutput]


class StudentDashboard(BaseModel):
    completion: dict[str, bool]
    features: FeatureOutput
    latest_run: RunSummary | None
    recommendations: list[RankedCareer]
    reports: list[ReportSummary]


def access_output(row: CounsellingAccess) -> AccessOutput:
    return AccessOutput.model_validate(row, from_attributes=True)


def feature_output(database: Database, subject: UUID) -> FeatureOutput:
    result = FeatureOutput.model_validate(refresh_features(database, subject), from_attributes=True)
    if result.generated_at.tzinfo is None:
        result.generated_at = result.generated_at.replace(tzinfo=timezone.utc)
    return result


def authorized_review(database: Database, counsellor: Subject, student: UUID) -> None:
    require_user(database, counsellor, "counsellor")
    require_user(database, student, "student", lock=True)
    row = database.get(CounsellingAccess, (student, counsellor))
    if row is None or not (row.assigned and row.guardian_approved and row.student_agreed):
        raise HTTPException(404, "Authorized student record not found")
    require_profile_consent(database, student)


@router.get("/students/me/dashboard", response_model=StudentDashboard)
def dashboard(subject: Subject, database: Database) -> StudentDashboard:
    student_access(database, subject)
    features = feature_output(database, subject)
    run = database.scalar(select(RecommendationRun).where(RecommendationRun.student_id == subject)
                          .order_by(RecommendationRun.created_at.desc(), RecommendationRun.id.desc()).limit(1))
    recommendations = list(database.scalars(select(RecommendationItem.result).where(
        RecommendationItem.run_id == run.id).order_by(RecommendationItem.rank))) if run else []
    reports = database.scalars(
        select(ExplanationReport).join(RecommendationRun).where(RecommendationRun.student_id == subject)
        .order_by(ExplanationReport.created_at.desc(), ExplanationReport.id.desc()).limit(10)
    )
    result = StudentDashboard(
        completion={name: name not in features.missing for name in FEATURE_KINDS}, features=features,
        latest_run=run_summary(run) if run else None, recommendations=recommendations,
        reports=[report_summary(report) for report in reports],
    )
    database.commit()
    return result


@router.put("/admin/counselling/{student_id}/{counsellor_id}", response_model=AccessOutput)
def assign_counsellor(
    student_id: UUID, counsellor_id: UUID, payload: Assignment, subject: Subject, database: Database,
) -> AccessOutput:
    require_user(database, subject, "administrator")
    require_user(database, counsellor_id, "counsellor")
    require_user(database, student_id, "student", lock=True)
    row = database.get(CounsellingAccess, (student_id, counsellor_id))
    if row is None:
        row = CounsellingAccess(student_id=student_id, counsellor_id=counsellor_id, student_agreed=False)
        database.add(row)
    if not payload.assigned:
        row.student_agreed = False
    row.assigned = payload.assigned
    row.guardian_approved = payload.assigned and payload.guardian_approved
    row.administrator_id = subject
    row.updated_at = datetime.now(timezone.utc)
    result = access_output(row)
    database.commit()
    return result


@router.get("/students/me/counsellors", response_model=list[AccessOutput])
def student_counsellors(subject: Subject, database: Database) -> list[AccessOutput]:
    require_user(database, subject, "student")
    rows = database.scalars(select(CounsellingAccess).where(CounsellingAccess.student_id == subject,
                                                           CounsellingAccess.assigned.is_(True)))
    return [access_output(row) for row in rows]


@router.put("/students/me/counsellors/{counsellor_id}", response_model=AccessOutput)
def change_sharing(counsellor_id: UUID, payload: Sharing, subject: Subject, database: Database) -> AccessOutput:
    require_user(database, subject, "student", lock=True)
    row = database.get(CounsellingAccess, (subject, counsellor_id))
    if row is None or not row.assigned:
        raise HTTPException(404, "Counsellor assignment not found")
    if payload.agreed:
        require_profile_consent(database, subject)
    row.student_agreed = payload.agreed
    row.updated_at = datetime.now(timezone.utc)
    result = access_output(row)
    database.commit()
    return result


@router.get("/counsellor/students", response_model=list[UUID])
def counsellor_students(subject: Subject, database: Database) -> list[UUID]:
    require_user(database, subject, "counsellor")
    ids = database.scalars(
        select(CounsellingAccess.student_id).join(User, User.id == CounsellingAccess.student_id)
        .where(CounsellingAccess.counsellor_id == subject, CounsellingAccess.assigned.is_(True),
               CounsellingAccess.guardian_approved.is_(True), CounsellingAccess.student_agreed.is_(True),
               User.role == "student").order_by(CounsellingAccess.student_id)
    ).all()
    return [student for student in ids if (
        (consent := consent_status(database, student)).student_assent and consent.guardian_authorisation
    )]


@router.get("/counsellor/students/{student_id}", response_model=StudentReview)
def review_student(student_id: UUID, subject: Subject, database: Database) -> StudentReview:
    authorized_review(database, subject, student_id)
    careers = database.scalars(select(CareerProfile).where(CareerProfile.catalogue_version == active_catalogue(database))
                               .order_by(CareerProfile.title)).all()
    evaluations = database.scalars(select(ExpertEvaluation).where(
        ExpertEvaluation.student_id == student_id, ExpertEvaluation.counsellor_id == subject,
    ).order_by(ExpertEvaluation.updated_at.desc())).all()
    output = StudentReview(
        features=feature_output(database, student_id),
        careers=[CareerOption.model_validate(item, from_attributes=True) for item in careers],
        evaluations=[EvaluationOutput.model_validate(item, from_attributes=True) for item in evaluations],
    )
    database.commit()
    return output


@router.put("/counsellor/students/{student_id}/evaluation", response_model=EvaluationOutput)
def evaluate_student(
    student_id: UUID, payload: EvaluationInput, subject: Subject, database: Database,
) -> EvaluationOutput:
    authorized_review(database, subject, student_id)
    career = database.get(CareerProfile, payload.career_id)
    if career is None or career.catalogue_version != active_catalogue(database):
        raise HTTPException(404, "Career not in current catalogue")
    record = database.scalar(select(ExpertEvaluation).where(
        ExpertEvaluation.student_id == student_id, ExpertEvaluation.counsellor_id == subject,
        ExpertEvaluation.career_id == payload.career_id,
    ))
    if record is None:
        record = ExpertEvaluation(student_id=student_id, counsellor_id=subject, career_id=payload.career_id)
        database.add(record)
    record.rating, record.rationale = payload.rating, payload.rationale
    record.updated_at = datetime.now(timezone.utc)
    result = EvaluationOutput.model_validate(record, from_attributes=True)
    database.commit()
    return result


def owned_feedback_report(database: Database, subject: Subject, run_id: UUID, report_id: UUID) -> None:
    run = owned_run(database, subject, run_id)
    report = database.get(ExplanationReport, report_id)
    if report is None or report.run_id != run.id:
        raise HTTPException(404, "Career explanation report not found")


@router.get("/recommendations/runs/{run_id}/reports/{report_id}/feedback", response_model=FeedbackOutput | None)
def read_feedback(run_id: UUID, report_id: UUID, subject: Subject, database: Database) -> FeedbackOutput | None:
    owned_feedback_report(database, subject, run_id, report_id)
    feedback = database.get(StudentFeedback, report_id)
    return FeedbackOutput.model_validate(feedback, from_attributes=True) if feedback else None


@router.put("/recommendations/runs/{run_id}/reports/{report_id}/feedback", response_model=FeedbackOutput)
def save_feedback(
    run_id: UUID, report_id: UUID, payload: FeedbackInput, subject: Subject, database: Database,
) -> FeedbackOutput:
    owned_feedback_report(database, subject, run_id, report_id)
    feedback = database.get(StudentFeedback, report_id)
    if feedback is None:
        feedback = StudentFeedback(report_id=report_id)
        database.add(feedback)
    feedback.rating, feedback.feedback = payload.rating, payload.feedback
    feedback.updated_at = datetime.now(timezone.utc)
    result = FeedbackOutput.model_validate(feedback, from_attributes=True)
    database.commit()
    return result
