from datetime import date
from io import BytesIO
from uuid import UUID, uuid4

from pypdf import PdfReader
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import User
from app.services.rag.documents import live_sources
from app.services.rag.models import CareerDocument
from test_riasec import permit


def test_phase8_student_counsellor_admin_workflow(app_client):
    client, engine, headers = app_client
    student, other, admin, counsellor, outsider = (uuid4() for _ in range(5))
    with Session(engine) as database:
        database.add_all([User(id=admin, role="administrator"), User(id=counsellor, role="counsellor"),
                          User(id=outsider, role="counsellor")])
        database.commit()
    permit(client, headers, student, admin)
    permit(client, headers, other, admin)

    def request(method, path, actor=student, status=200, **kwargs):
        result = client.request(method, "/api/v1" + path, headers=headers(actor), **kwargs)
        assert result.status_code == status, result.text
        return result

    dashboard = "/students/me/dashboard"
    assert request("GET", dashboard).json()["completion"]["academics"] is False
    request("PATCH", "/academics", json={"grade": 10, "board": "Demo"})
    request("POST", "/academics", status=201, json={"subject": "Mathematics", "marks": 81, "maximum_marks": 100})
    run = request("POST", "/recommendations/runs", status=201, json={"top_k": 1}).json()
    report_path = f"/recommendations/runs/{run['id']}/reports"
    report = request("POST", report_path, status=201).json()
    endpoint = f"{report_path}/{report['id']}"
    assert request("GET", dashboard).json()["reports"][0]["id"] == report["id"]
    assert request("GET", endpoint + "/feedback").json() is None
    feedback = {"rating": 4, "feedback": "Clear <practice> feedback"}
    request("PUT", endpoint + "/feedback", json=feedback)
    assert request("GET", endpoint + "/feedback").json()["feedback"] == feedback["feedback"]
    request("GET", endpoint + "/feedback", actor=other, status=404)
    pdf = request("GET", endpoint + "/pdf")
    assert pdf.headers["content-type"] == "application/pdf" and pdf.headers["cache-control"] == "no-store"
    pages = PdfReader(BytesIO(pdf.content)).pages
    assert "CareerNova exploration report" in pages[0].extract_text()
    request("GET", endpoint + "/pdf", actor=other, status=404)

    assignment = f"/admin/counselling/{student}/{counsellor}"
    review = f"/counsellor/students/{student}"
    assert request("GET", "/counsellor/students", actor=counsellor).json() == []
    request("PUT", assignment, status=403, json={"assigned": True, "guardian_approved": True})
    request("PUT", assignment, actor=admin, json={"assigned": True, "guardian_approved": False})
    request("GET", review, actor=counsellor, status=404)
    request("PUT", f"/students/me/counsellors/{counsellor}", json={"agreed": True})
    request("GET", review, actor=counsellor, status=404)
    request("PUT", assignment, actor=admin, json={"assigned": True, "guardian_approved": True})
    assert request("GET", "/counsellor/students", actor=counsellor).json() == [str(student)]
    request("GET", review, actor=outsider, status=404)
    data = request("GET", review, actor=counsellor).json()
    assert data["features"]["features"]["academics"]["mathematics"] == 0.81
    assert "recommendations" not in data
    evaluation = {"career_id": data["careers"][0]["id"], "rating": 3, "rationale": "Review with a practice activity"}
    request("PUT", review + "/evaluation", actor=counsellor, json=evaluation)
    assert request("GET", review, actor=counsellor).json()["evaluations"][0]["rating"] == 3
    assert request("GET", f"/recommendations/runs/{run['id']}").json() == run
    request("PUT", f"/students/me/counsellors/{counsellor}", json={"agreed": False})
    request("PUT", review + "/evaluation", actor=counsellor, status=404, json=evaluation)
    request("PUT", f"/students/me/counsellors/{counsellor}", json={"agreed": True})
    request("POST", f"/admin/students/{student}/guardian-consent", actor=admin, json={"granted": False})
    assert request("GET", "/counsellor/students", actor=counsellor).json() == []
    request("GET", review, actor=counsellor, status=403)


def test_admin_publication_preserves_versioned_runs_and_drafts(app_client):
    client, engine, headers = app_client
    student, admin = uuid4(), uuid4()
    with Session(engine) as database:
        database.add(User(id=admin, role="administrator"))
        database.commit()
    permit(client, headers, student, admin)

    def call(method, path, status=200, actor=admin, **kwargs):
        response = client.request(method, "/api/v1" + path, headers=headers(actor), **kwargs)
        assert response.status_code == status, response.text
        return response.json()

    path = "/admin/catalogue"
    call("GET", path, status=403, actor=student)
    before = call("GET", path)
    call("PATCH", "/academics", actor=student, json={"grade": 10, "board": "Demo"})
    call("POST", "/academics", status=201, actor=student,
         json={"subject": "Mathematics", "marks": 80, "maximum_marks": 100})
    old = call("POST", "/recommendations/runs", status=201, actor=student, json={})
    changed = {**before, "version": "catalogue-test-v2"}
    call("POST", path, status=201, json=changed)
    call("POST", path, status=409, json=changed)
    assert call("POST", "/recommendations/runs", status=201, actor=student, json={})["catalogue_version"] == changed["version"]
    assert call("GET", f"/recommendations/runs/{old['id']}", actor=student)["catalogue_version"] == before["version"]

    path = "/admin/assessment-definitions"
    definition = next(item for item in call("GET", path) if item["kind"] == "personality")
    bank = next(item for item in call("GET", "/assessments", actor=student) if item["version"] == definition["version"])
    draft = call("POST", "/attempts", actor=student, json={"assessment_id": bank["id"]})
    call("POST", path, status=201, json={**definition, "version": "personality-v2"})
    assert call("GET", f"/attempts/{draft['id']}", actor=student)["definition"]["version"] == definition["version"]
    interest = call("GET", "/admin/riasec-definition")
    call("POST", "/admin/riasec-definition", status=201, json={**interest, "version": "riasec-test-v2"})
    assert call("GET", "/riasec", actor=student)["version"] == "riasec-test-v2"

    career_id = UUID(call("GET", "/admin/rag/careers")[0]["id"])
    with Session(engine) as database:
        older, latest = [CareerDocument(
            career_profile_id=career_id, title="Example source", publisher="Example publisher",
            source_url="https://example.org/guide", revision=revision, verified_on=date(2025, 1, 2),
            source_text="Example text", content_hash="example", embedding_model="test", chunker_version="test",
        ) for revision in (1, 2)]
        database.add_all([older, latest])
        database.flush()
        document_id = latest.id
        database.commit()
    call("GET", "/admin/rag/documents", status=403, actor=student)
    call("POST", f"/admin/rag/documents/{document_id}/withdraw")
    assert any(row["id"] == str(document_id) and row["withdrawn_at"] for row in call("GET", "/admin/rag/documents"))
    with Session(engine) as database:
        assert database.scalars(select(CareerDocument).where(live_sources())).all() == []
