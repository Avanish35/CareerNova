from datetime import datetime, timedelta, timezone
from decimal import Decimal
from uuid import UUID, uuid4

import pytest
from sqlalchemy.orm import Session

from app.assessment_models import AssessmentAttempt, AssessmentDefinition, StudentFeatures
from app.assessment_scoring import DIMENSIONS, academic_ratio, score_assessment
from app.models import User
from test_riasec import permit


@pytest.mark.parametrize("kind", ["personality", "emotional_intelligence"])
def test_preference_and_emotion_reverse_scoring(kind):
    questions = [
        {"id": f"{dimension}-{reverse}", "dimension": dimension, "reverse": reverse}
        for dimension in DIMENSIONS[kind] for reverse in (False, True)
    ]
    ratings = {question["id"]: 1 if question["reverse"] else 5 for question in questions}
    assert all(score == {"raw": 10, "minimum": 2, "maximum": 10, "normalized": 1}
               for score in score_assessment(kind, questions, ratings).values())
    neutral = dict.fromkeys(ratings, 3)
    assert all(score["normalized"] == 0.5 for score in score_assessment(kind, questions, neutral).values())


def test_academic_and_aptitude_normalization():
    assert academic_ratio(Decimal("9.2"), Decimal("10")) == academic_ratio(Decimal("92"), Decimal("100")) == 0.92
    with pytest.raises(ValueError):
        academic_ratio(Decimal("1"), Decimal("0"))
    items = [{"id": dimension, "dimension": dimension, "correct": 2} for dimension in DIMENSIONS["aptitude"]]
    scores = score_assessment("aptitude", items, {"numerical": 2, "logical": 3})
    assert scores["numerical"]["normalized"] == 1
    assert scores["logical"]["normalized"] == scores["verbal"]["normalized"] == 0


@pytest.fixture
def authorized(app_client):
    client, engine, headers = app_client
    student, other, admin = uuid4(), uuid4(), uuid4()
    with Session(engine) as database:
        database.add(User(id=admin, role="administrator"))
        database.commit()
    permit(client, headers, student, admin)
    permit(client, headers, other, admin)
    return client, engine, student, headers(student), headers(other), headers(admin)


def test_complete_feature_snapshot_ownership_and_academic_changes(authorized):
    client, engine, student, owner, other, admin = authorized

    def request(method, path, code=200, who=owner, **kwargs):
        response = client.request(method, "/api/v1" + path, headers=who, **kwargs)
        assert response.status_code == code, response.text
        return response.json() if code != 204 else None

    path = "/students/me/features"
    assert client.get("/api/v1" + path).status_code == 401
    request("GET", path, 403, admin)
    initial = request("GET", path)
    assert len(initial["missing"]) == 5 and all(value is None for value in initial["features"].values())
    assert request("GET", path)["generated_at"] == initial["generated_at"]

    request("PATCH", "/academics", json={"grade": 10, "board": "Test State Board"})
    request("POST", "/academics", 422, json={"subject": "Maths", "marks": 11, "maximum_marks": 10})
    mark = request("POST", "/academics", 201, json={"subject": "Maths", "marks": 9, "maximum_marks": 10})
    record = f"/academics/{mark['id']}"
    request("PATCH", record, 404, other, json={"subject": "Maths", "marks": 8, "maximum_marks": 10})
    request("DELETE", record, 404, other)
    assert request("PATCH", record, json={"subject": "Maths", "marks": 37, "maximum_marks": 50})["normalized"] == 0.74

    riasec = request("POST", "/riasec/attempts")
    for question in riasec["questions"]:
        request("PUT", f"/riasec/attempts/{riasec['attempt_id']}/answers/{question['id']}", json={"rating": 4})
    request("POST", f"/riasec/attempts/{riasec['attempt_id']}/submit")

    for bank in request("GET", "/assessments"):
        if bank["difficulty"] == "challenge":
            continue
        definition = request("GET", f"/assessments/{bank['id']}")
        assert all(not {"correct", "reverse", "dimension"} & question.keys() for question in definition["questions"])
        payload = {"assessment_id": bank["id"]}
        draft = request("POST", "/attempts", json=payload)
        assert request("POST", "/attempts", json=payload)["id"] == draft["id"]
        attempt = f"/attempts/{draft['id']}"
        question = definition["questions"][0]["id"]
        request("GET", attempt, 404, other)
        request("GET", attempt + "/results", 409)
        request("POST", attempt + "/submit", 409)
        request("PATCH", attempt + "/answers", 422, json={"answers": {question: 99}})
        request("PATCH", attempt + "/answers", json={"answers": {question: 3}})
        assert request("GET", attempt)["answers"] == {question: 3}
        request("PATCH", attempt + "/answers", json={"answers": {row["id"]: 3 for row in definition["questions"]}})
        result = request("POST", attempt + "/submit")
        assert request("POST", attempt + "/submit") == result
        assert request("GET", attempt + "/results") == result
        request("GET", attempt + "/results", 404, other)
    features = request("GET", path)
    assert not features["missing"]
    assert features["features"]["academics"] == {"maths": 0.74}
    assert features["features"]["riasec"]["R"] == 0.75
    assert features["features"]["personality"]["judging"] == 0.5
    assert features["features"]["emotional_intelligence"]["empathy"] == 0.5
    assert features["raw"]["academics"]["maths"]["maximum_marks"] == "50.00"
    assert features["sources"]["aptitude"]["difficulty"] == "standard"
    request("DELETE", record, 204)
    with Session(engine) as database:
        assert database.get(StudentFeatures, student).missing == ["academics"]
    assert len(request("GET", path, who=other)["missing"]) == 5


def test_timed_attempt_stays_pinned_and_scores_saved_answers(authorized):
    client, engine, _, owner, _, _ = authorized
    bank = next(item for item in client.get("/api/v1/assessments", headers=owner).json() if item["difficulty"] == "challenge")
    attempt = client.post("/api/v1/attempts", headers=owner, json={"assessment_id": bank["id"]}).json()
    assert attempt["deadline_at"]
    path = f"/api/v1/attempts/{attempt['id']}"
    assert client.patch(path + "/answers", headers=owner, json={"answers": {"q01": 3}}).status_code == 200
    with Session(engine) as database:
        old = database.get(AssessmentDefinition, UUID(bank["id"]))
        database.add(AssessmentDefinition(kind=old.kind, difficulty=old.difficulty, release=2, version="test-challenge-v2",
                                          title=old.title, questions=old.questions, time_limit_seconds=300))
        draft = database.get(AssessmentAttempt, UUID(attempt["id"]))
        draft.deadline_at = datetime.now(timezone.utc) - timedelta(seconds=1)
        database.commit()
    assert client.get(path, headers=owner).json()["definition"]["version"] == bank["version"]
    assert client.patch(path + "/answers", headers=owner, json={"answers": {"q02": 1}}).status_code == 409
    result = client.post(path + "/submit", headers=owner).json()
    assert result["scores"]["numerical"]["normalized"] == 0.5
    assert result["scores"]["verbal"]["normalized"] == 0
    assert client.post("/api/v1/attempts", headers=owner, json={"assessment_id": bank["id"]}).status_code == 409
