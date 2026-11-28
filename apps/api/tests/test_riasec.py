from uuid import uuid4

import pytest
from sqlalchemy.orm import Session

from app.models import User
from app.riasec_models import Instrument, Question
from app.riasec_scoring import DIMENSIONS, score_riasec

BASE = "/api/v1/riasec"


def permit(client, headers, student, admin):
    assert client.post("/api/v1/me", headers=headers(student)).status_code == 200
    assert client.post("/api/v1/me/consent", headers=headers(student), json={
        "purpose": "student_assent", "granted": True,
    }).status_code == 200
    assert client.post(f"/api/v1/admin/students/{student}/guardian-consent",
                       headers=headers(admin), json={"granted": True}).status_code == 200


def test_scoring_normalizes_each_dimension_and_rejects_invalid_answers():
    dimensions = {uuid4(): code for code in DIMENSIONS}
    ratings = dict(zip(dimensions, [1, 2, 3, 4, 5, 3], strict=True))
    assert [score["normalized"] for score in score_riasec(dimensions, ratings).values()] == [0, 25, 50, 75, 100, 50]
    last = next(reversed(ratings))
    ratings.pop(last)
    with pytest.raises(ValueError, match="Every question"):
        score_riasec(dimensions, ratings)
    ratings[last] = True
    with pytest.raises(ValueError, match="integers"):
        score_riasec(dimensions, ratings)


def test_riasec_round_trip_with_ownership_and_version_pinning(app_client):
    client, engine, headers = app_client
    student, other, admin = uuid4(), uuid4(), uuid4()
    with Session(engine) as database:
        database.add(User(id=admin, role="administrator"))
        database.commit()
    assert client.get(BASE).status_code == 401
    assert client.get(BASE, headers=headers(student)).status_code == 403
    permit(client, headers, student, admin)
    permit(client, headers, other, admin)
    owner = headers(student)
    initial = client.get(BASE, headers=owner).json()
    assert initial["demonstration"] and initial["attempt_id"] is None
    assert initial["license_url"].startswith("https://")
    assert len(initial["questions"]) == 18
    assert all(q["demonstration"] and "dimension" not in q for q in initial["questions"])

    started = client.post(f"{BASE}/attempts", headers=owner).json()
    attempt_id = started["attempt_id"]
    attempt = f"{BASE}/attempts/{attempt_id}"
    assert client.post(f"{BASE}/attempts", headers=owner).json()["attempt_id"] == attempt_id
    assert client.get(attempt, headers=headers(other)).status_code == 404
    assert client.get(attempt, headers=headers(admin)).status_code == 403
    assert client.post(f"{attempt}/submit", headers=owner).status_code == 409
    first = started["questions"][0]["id"]
    for invalid in (0, 6, True, "3"):
        assert client.put(f"{attempt}/answers/{first}", headers=owner, json={"rating": invalid}).status_code == 422
    assert client.put(f"{attempt}/answers/{uuid4()}", headers=owner, json={"rating": 5}).status_code == 404
    assert client.put(f"{attempt}/answers/{first}", headers=headers(other), json={"rating": 5}).status_code == 404
    assert client.put(f"{attempt}/answers/{first}", headers=owner, json={"rating": 2}).status_code == 200
    assert client.get(BASE, headers=owner).json()["answers"] == {first: 2}

    with Session(engine) as database:
        newer = Instrument(
            version="test-next", release=2, title="Test version", demonstration=True,
            attribution="Test", source_url="https://example.com", license_url="https://example.com",
        )
        database.add(newer)
        database.flush()
        for position, dimension in enumerate(DIMENSIONS, 1):
            database.add(Question(instrument_id=newer.id, position=position, prompt="Test question",
                                  dimension=dimension, demonstration=True))
        database.commit()
    assert client.get(BASE, headers=owner).json()["version"] == started["version"]
    newer_item = client.get(BASE, headers=headers(other)).json()["questions"][0]["id"]
    assert client.put(f"{attempt}/answers/{newer_item}", headers=owner, json={"rating": 5}).status_code == 404

    for item in started["questions"]:
        assert client.put(f"{attempt}/answers/{item['id']}", headers=owner, json={"rating": 5}).status_code == 200
    submitted = client.post(f"{attempt}/submit", headers=owner)
    assert submitted.status_code == 200
    assert submitted.headers["cache-control"] == "no-store"
    result = submitted.json()
    assert result["scoring_version"] == "riasec-linear-v1"
    assert result["scores"] == {code: {"raw": 15, "count": 3, "normalized": 100} for code in DIMENSIONS}
    assert client.post(f"{attempt}/submit", headers=owner).json() == result
    assert client.get(attempt, headers=owner).json() == result
    assert client.put(f"{attempt}/answers/{first}", headers=owner, json={"rating": 1}).status_code == 409
    assert client.get(BASE, headers=owner).json()["version"] == "test-next"

    client.post("/api/v1/me/consent", headers=owner, json={"purpose": "student_assent", "granted": False})
    assert client.get(attempt, headers=owner).status_code == 403
