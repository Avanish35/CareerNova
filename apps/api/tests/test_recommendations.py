from math import fsum, nan
from uuid import uuid4

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import User
from app.recommendation_engine import Candidate, normalize_features, rank_careers, resolve_weights
from app.recommendation_models import RecommendationItem, RecommendationRun
from test_riasec import permit


def candidate(key, targets):
    return Candidate(key, key, "Demonstration career", targets)


def test_normalization_preserves_zero_and_canonicalizes_subjects():
    assert normalize_features({
        "riasec": {" r ": 0}, "aptitude": None,
        "academics": {" Maths ": 0.4, "MATHEMATICS": 0.8, "Computer   Science": 0.95},
    }) == {"riasec": {"R": 0.0}, "academics": {"mathematics": 0.6, "computer science": 0.95}}
    for invalid in (True, nan, -1, 1.01, "80"):
        with pytest.raises(ValueError, match="between 0 and 1"):
            normalize_features({"riasec": {"R": invalid}})
    with pytest.raises(ValueError, match="Unknown feature key"):
        normalize_features({"aptitude": {"unrelated": 1}})


def test_explanations_and_coverage_for_all_five_dimensions():
    targets = {
        "riasec": {"R": 0.5, "I": 0.5}, "personality": {"extraversion": 0.0},
        "aptitude": {"numerical": 0.8}, "emotional_intelligence": {"empathy": 0.7},
        "academics": {"mathematics": 0.8},
    }
    observed = normalize_features({
        "riasec": {"R": 0.7}, "personality": {"extraversion": 0},
        "aptitude": {"numerical": 0.4}, "emotional_intelligence": {"empathy": 0.9},
        "academics": {"maths": 0.6},
    })
    result, = rank_careers([candidate("demo", targets)], observed, resolve_weights(), 5)
    assert result["coverage"] == 0.85
    assert result["compatibility"] == pytest.approx(0.62 / 0.85, abs=1e-6)
    assert result["dimensions"]["riasec"]["missing_features"] == ["I"]
    assert result["dimensions"]["personality"]["score"] == 1
    assert result["dimensions"]["aptitude"]["score"] == 0.5
    assert result["dimensions"]["emotional_intelligence"]["score"] == 1
    assert result["dimensions"]["academics"]["score"] == pytest.approx(0.75)
    assert fsum(row["effective_weight"] for row in result["dimensions"].values()) == pytest.approx(1)


def test_top_k_ties_weights_and_no_evidence():
    careers = [
        candidate("z", {"riasec": {"R": 1}, "aptitude": {"numerical": 0.5}}),
        candidate("a", {"riasec": {"R": 1}, "aptitude": {"numerical": 0.5}}),
        candidate("partial", {"riasec": {"R": 1, "I": 1}}),
    ]
    features = {"riasec": {"R": 1}, "aptitude": {"numerical": 0.1}}
    defaults = resolve_weights()
    assert rank_careers(careers, {}, defaults, 5) == []
    assert rank_careers(careers, features, defaults, 1)[0]["career_id"] == "partial"
    interest_only = resolve_weights({group: float(group == "riasec") for group in defaults})
    results = rank_careers(careers, features, interest_only, 2)
    assert [row["career_id"] for row in results] == ["a", "z"]
    assert [row["rank"] for row in results] == [1, 2]
    assert rank_careers(list(reversed(careers)), features, interest_only, 2) == results
    for bad in ({"riasec": nan}, {"unknown": 0.5}, dict.fromkeys(defaults, 0)):
        with pytest.raises(ValueError):
            resolve_weights(bad)
    with pytest.raises(ValueError):
        rank_careers(careers, features, defaults, 0)


def test_run_persistence_and_student_scope(app_client):
    client, engine, headers = app_client
    student, other, admin = uuid4(), uuid4(), uuid4()
    with Session(engine) as database:
        database.add(User(id=admin, role="administrator"))
        database.commit()
    permit(client, headers, student, admin)
    permit(client, headers, other, admin)
    owner = headers(student)
    endpoint = "/api/v1/recommendations/runs"
    assert client.post(endpoint, json={}).status_code == 401
    assert client.post(endpoint, headers=headers(admin), json={}).status_code == 403
    assert client.post(endpoint, headers=owner, json={}).status_code == 409
    assert client.post(endpoint, headers=owner, json={"student_id": str(other)}).status_code == 422
    assert client.post(endpoint, headers=owner, json={"weights": dict.fromkeys(resolve_weights(), 0)}).status_code == 422
    assert client.patch("/api/v1/academics", headers=owner, json={"grade": 10, "board": "Test Board"}).status_code == 200
    record = client.post("/api/v1/academics", headers=owner, json={
        "subject": "Maths", "marks": 35, "maximum_marks": 100,
    }).json()

    response = client.post(endpoint, headers=owner, json={"top_k": 3, "weights": {"academics": 0.5}})
    assert response.status_code == 201, response.text
    assert response.headers["cache-control"] == "no-store"
    run = response.json()
    assert run["feature_version"] == "student-features-v1"
    assert run["algorithm_version"] == "career-compatibility-v1"
    assert run["demonstration_catalogue"]
    assert run["inputs"]["features"] == {"academics": {"mathematics": 0.35}}
    assert len(run["inputs"]["missing_dimensions"]) == 4
    assert len(run["results"]) == 3
    assert all(row["compatibility"] == 0.5 and row["coverage"] < 1 for row in run["results"])
    assert client.get(f"{endpoint}/{run['id']}", headers=headers(other)).status_code == 404
    assert client.get(endpoint, headers=headers(other)).json() == []
    assert client.get(endpoint + "?limit=1", headers=owner).json()[0]["id"] == run["id"]
    assert client.get(endpoint + "?offset=1", headers=owner).json() == []

    assert client.patch(f"/api/v1/academics/{record['id']}", headers=owner, json={
        "subject": "Maths", "marks": 70, "maximum_marks": 100,
    }).status_code == 200
    assert client.get(f"{endpoint}/{run['id']}", headers=owner).json() == run
    assert client.post(endpoint, headers=owner, json={"top_k": 1}).json()["results"][0]["compatibility"] == 1
    with Session(engine) as database:
        assert database.scalar(select(func.count()).select_from(RecommendationRun)) == 2
        assert database.scalar(select(func.count()).select_from(RecommendationItem)) == 4
