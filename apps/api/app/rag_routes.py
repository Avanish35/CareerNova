from datetime import datetime, timezone
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import load_only

from .assessment_routes import student_access
from .models import StudentProfile
from .profile_routes import Database, Subject, no_store, require_user
from .recommendation_models import CareerProfile, RecommendationItem, RecommendationRun
from .recommendation_routes import RankedCareer, active_catalogue
from .services.rag.documents import DocumentConflict, available_careers, ingest_document, retrieve_evidence
from .services.rag.explanations import build_explanations
from .services.rag.models import EMBEDDING_DIMENSIONS, EMBEDDING_MODEL, ExplanationReport
from .services.rag.provider import PROMPT_VERSION, OpenAIProvider, ProviderUnavailable, validate_vectors
from .services.rag.schemas import DocumentInput, IngestedDocument, Report, ReportSummary
from .services.report_pdf import render_report

router = APIRouter(prefix="/api/v1", dependencies=[Depends(no_store)])


class CareerSourceTarget(BaseModel):
    id: UUID
    key: str
    title: str
    catalogue_version: str


def get_provider(request: Request) -> OpenAIProvider:
    settings = request.app.state.settings
    key = settings.openai_api_key.get_secret_value() if settings.openai_api_key else None
    return OpenAIProvider(key, settings.rag_explanation_model)


Provider = Annotated[OpenAIProvider, Depends(get_provider)]


def owned_run(database: Database, subject: Subject, run_id: UUID) -> RecommendationRun:
    student_access(database, subject)
    run = database.scalar(select(RecommendationRun).where(
        RecommendationRun.id == run_id, RecommendationRun.student_id == subject,
    ))
    if run is None:
        raise HTTPException(404, "Recommendation run not found")
    return run


def report_summary(report: ExplanationReport) -> ReportSummary:
    created = report.created_at
    return ReportSummary(
        id=report.id, run_id=report.run_id, created_at=created if created.tzinfo else created.replace(tzinfo=timezone.utc),
        prompt_version=report.prompt_version, explanation_model=report.explanation_model,
    )


def report_output(report: ExplanationReport, run: RecommendationRun) -> Report:
    return Report(
        **report_summary(report).model_dump(),
        algorithm_version=run.algorithm_version, catalogue_version=run.catalogue_version,
        embedding_model=report.embedding_model,
        embedding_dimensions=report.embedding_dimensions, minimum_similarity=report.minimum_similarity,
        careers=report.careers,
    )


@router.get("/admin/rag/careers", response_model=list[CareerSourceTarget])
def document_targets(subject: Subject, database: Database) -> list[CareerSourceTarget]:
    require_user(database, subject, "administrator")
    careers = database.scalars(select(CareerProfile).where(
        CareerProfile.catalogue_version == active_catalogue(database),
    ).order_by(CareerProfile.key))
    return [CareerSourceTarget.model_validate(career, from_attributes=True) for career in careers]


@router.post("/admin/rag/documents", response_model=IngestedDocument)
def add_document(payload: DocumentInput, subject: Subject, database: Database, provider: Provider) -> IngestedDocument:
    require_user(database, subject, "administrator")
    try:
        result = ingest_document(database, payload, provider)
    except ValueError as error:
        raise HTTPException(422, str(error)) from None
    except DocumentConflict as error:
        raise HTTPException(409, str(error)) from None
    except LookupError:
        raise HTTPException(404, "Career profile not found") from None
    except ProviderUnavailable:
        raise HTTPException(503, "Career document embedding is unavailable") from None
    require_user(database, subject, "administrator", lock=True)
    database.commit()
    return result


@router.post("/recommendations/runs/{run_id}/reports", response_model=Report, status_code=201)
def generate_report(
    run_id: UUID, request: Request, subject: Subject, database: Database, provider: Provider,
) -> Report:
    run = owned_run(database, subject, run_id)
    features = run.inputs["features"]
    school_class = run.inputs.get("school_class") or run.inputs.get("sources", {}).get("academics", {}).get("grade")
    if school_class is None:
        school_class = database.scalar(select(StudentProfile.grade).where(StudentProfile.user_id == subject))
    rows = database.execute(select(RecommendationItem.career_profile_id, RecommendationItem.result)
                            .where(RecommendationItem.run_id == run_id).order_by(RecommendationItem.rank)).all()
    ranked = [RankedCareer.model_validate(result) for _, result in rows]
    if not ranked:
        raise HTTPException(409, "This recommendation run has no saved results")
    known = available_careers(database, [profile_id for profile_id, _ in rows])
    targets = [(profile_id, item) for (profile_id, _), item in zip(rows, ranked, strict=True) if profile_id in known]
    minimum = request.app.state.settings.rag_minimum_similarity
    database.rollback()
    evidence = {item.career_id: [] for item in ranked}
    try:
        if targets:
            vectors = validate_vectors(provider.embed([
                f"{item.title}: India Classes 9 to 12, education streams, degrees, entrance examinations and skills"
                for _, item in targets
            ]), len(targets))
            for (profile_id, item), vector in zip(targets, vectors, strict=True):
                evidence[item.career_id] = retrieve_evidence(database, profile_id, vector, item.rank, minimum)
            database.rollback()
        careers, model = build_explanations(ranked, evidence, provider, features, school_class)
    except ProviderUnavailable:
        raise HTTPException(503, "Career explanation service is unavailable") from None

    # Consent can be withdrawn while an external request is in progress.
    run = owned_run(database, subject, run_id)
    report = ExplanationReport(
        run_id=run.id, created_at=datetime.now(timezone.utc), prompt_version=PROMPT_VERSION, embedding_model=EMBEDDING_MODEL,
        embedding_dimensions=EMBEDDING_DIMENSIONS, minimum_similarity=minimum, explanation_model=model,
        retrieved={career: [source.model_dump(mode="json") for source in sources] for career, sources in evidence.items()},
        careers=[career.model_dump(mode="json") for career in careers],
    )
    database.add(report)
    database.flush()
    result = report_output(report, run)
    database.commit()
    return result


@router.get("/recommendations/runs/{run_id}/reports", response_model=list[ReportSummary])
def list_reports(run_id: UUID, subject: Subject, database: Database) -> list[ReportSummary]:
    run = owned_run(database, subject, run_id)
    reports = database.scalars(
        select(ExplanationReport)
        .options(load_only(ExplanationReport.id, ExplanationReport.run_id, ExplanationReport.created_at,
                           ExplanationReport.prompt_version, ExplanationReport.explanation_model))
        .where(ExplanationReport.run_id == run.id)
        .order_by(ExplanationReport.created_at.desc(), ExplanationReport.id.desc()).limit(50)
    )
    return [report_summary(report) for report in reports]


@router.get("/recommendations/runs/{run_id}/reports/{report_id}", response_model=Report)
def read_report(run_id: UUID, report_id: UUID, subject: Subject, database: Database) -> Report:
    run = owned_run(database, subject, run_id)
    report = database.scalar(select(ExplanationReport).where(
        ExplanationReport.id == report_id, ExplanationReport.run_id == run.id,
    ))
    if report is None:
        raise HTTPException(404, "Career explanation report not found")
    return report_output(report, run)


@router.get("/recommendations/runs/{run_id}/reports/{report_id}/pdf", response_class=Response,
            responses={200: {"content": {"application/pdf": {}}}})
def export_report(run_id: UUID, report_id: UUID, subject: Subject, database: Database) -> Response:
    report = read_report(run_id, report_id, subject, database)
    return Response(render_report(report), media_type="application/pdf", headers={
        "Content-Disposition": f'attachment; filename="careernova-report-{report.id}.pdf"',
        "Cache-Control": "no-store",
    })
