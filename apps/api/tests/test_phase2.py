from datetime import datetime, timedelta, timezone
from uuid import uuid4

import jwt
from cryptography.hazmat.primitives.asymmetric import ec
from sqlalchemy.orm import Session

from app.models import User

PROFILE = {
    "grade": 11, "board": " CBSE ", "stream": "Science", "interests": ["Robotics"],
    "marks": [{"subject": "Mathematics", "marks": "89.50", "maximum_marks": "100"}],
}


def test_signatures_and_claims(app_client):
    client, _, headers = app_client
    now = datetime.now(timezone.utc)
    wrong_key = ec.generate_private_key(ec.SECP256R1())
    assert client.get("/api/v1/me").status_code == 401
    for invalid in (
        {"signing_key": wrong_key}, {"exp": now - timedelta(minutes=1)},
        {"iat": now + timedelta(minutes=1)}, {"aud": "other"}, {"iss": "https://other.example.com"},
        {"role": "service_role"}, {"is_anonymous": True}, {"sub": "invalid"}, {"session_id": "invalid"},
    ):
        response = client.post("/api/v1/me", headers=headers(**invalid))
        assert response.status_code == 401
        assert response.headers["www-authenticate"] == "Bearer"
    forged = jwt.encode({"sub": str(uuid4())}, "not-a-valid-signing-secret" * 2, algorithm="HS256",
                        headers={"kid": "signing-key"})
    assert client.post("/api/v1/me", headers={"Authorization": f"Bearer {forged}"}).status_code == 401


def test_auth_configuration_and_key_service_fail_closed(app_client, monkeypatch):
    client, _, headers = app_client
    verifier = client.app.state.verifier

    def unavailable():
        raise jwt.PyJWKClientConnectionError("provider network details")

    monkeypatch.setattr(verifier.keys, "fetch_data", unavailable)
    response = client.post("/api/v1/me", headers=headers())
    assert response.status_code == 503
    assert response.json() == {"detail": "Authentication temporarily unavailable"}
    monkeypatch.setattr(client.app.state, "verifier", None)
    assert client.post("/api/v1/me", headers=headers()).status_code == 503


def test_account_roles_and_self_provisioning(app_client):
    client, engine, headers = app_client
    student_id, admin_id, counsellor_id, researcher_id = (uuid4() for _ in range(4))
    student = headers(student_id, user_metadata={"role": "administrator"}, app_metadata={"role": "administrator"})
    assert client.get("/api/v1/me", headers=student).status_code == 404
    expected = {"id": str(student_id), "role": "student"}
    assert client.post("/api/v1/me", headers=student).json() == expected
    assert client.post("/api/v1/me", headers=student).json() == expected
    assert client.get("/api/v1/me", headers=student).json() == expected
    assert client.get("/api/v1/admin/access", headers=student).status_code == 403
    assert client.get("/api/v1/counsellor/access", headers=student).status_code == 403
    with Session(engine) as database:
        database.add_all([
            User(id=admin_id, role="administrator"), User(id=counsellor_id, role="counsellor"),
            User(id=researcher_id, role="researcher"),
        ])
        database.commit()
    assert client.get("/api/v1/admin/access", headers=headers(admin_id)).status_code == 200
    assert client.get("/api/v1/counsellor/access", headers=headers(counsellor_id)).status_code == 200
    assert client.get("/api/v1/me/profile", headers=headers(counsellor_id)).status_code == 403
    assert client.get("/api/v1/admin/access", headers=headers(researcher_id)).status_code == 403


def test_profile_lifecycle_consent_and_ownership(app_client):
    client, engine, headers = app_client
    student_id, other_id, admin_id = uuid4(), uuid4(), uuid4()
    student, other, admin = headers(student_id), headers(other_id), headers(admin_id)
    profile = "/api/v1/me/profile"
    consent = "/api/v1/me/consent"
    guardian = f"/api/v1/admin/students/{student_id}/guardian-consent"
    for account in (student, other):
        assert client.post("/api/v1/me", headers=account).status_code == 200
    with Session(engine) as database:
        database.add(User(id=admin_id, role="administrator"))
        database.commit()

    assert client.put(profile, headers=student, json=PROFILE).status_code == 403
    assert client.post(guardian, headers=other, json={"granted": True}).status_code == 403
    assert client.post(consent, headers=student, json={
        "purpose": "guardian_authorisation", "granted": True,
    }).status_code == 422
    assert client.post(consent, headers=student, json={
        "purpose": "student_assent", "granted": True,
    }).json()["student_assent"]
    assert client.put(profile, headers=student, json=PROFILE).status_code == 403
    assert client.post(guardian, headers=admin, json={"granted": True}).json()["guardian_authorisation"]
    assert client.get(profile, headers=student).status_code == 404

    saved = client.put(profile, headers=student, json=PROFILE)
    assert saved.status_code == 200, saved.text
    assert saved.headers["cache-control"] == "no-store"
    assert saved.json()["board"] == "CBSE"
    assert client.get(profile, headers=student).json()["marks"][0]["marks"] == "89.50"
    assert client.get(profile, headers=other).status_code == 403
    assert client.post(consent, headers=other, json={
        "purpose": "research_preference", "granted": True,
    }).json()["research_preference"]
    assert client.get(profile, headers=other).status_code == 403
    assert client.post(consent, headers=other, json={
        "purpose": "student_assent", "granted": True,
    }).status_code == 200
    other_guardian = f"/api/v1/admin/students/{other_id}/guardian-consent"
    assert client.post(other_guardian, headers=admin, json={"granted": True}).status_code == 200
    assert client.get(profile, headers=other).status_code == 404
    assert client.put(profile, headers=other, json={**PROFILE, "user_id": str(student_id)}).status_code == 422
    assert client.put(profile, headers=student, json={**PROFILE, "grade": 9}).status_code == 422
    assert client.put(profile, headers=student, json={**PROFILE, "marks": [
        {"subject": "Math", "marks": "101", "maximum_marks": "100"},
    ]}).status_code == 422
    assert client.put(profile, headers=student, json={**PROFILE, "marks": [
        *PROFILE["marks"], {"subject": "mathematics", "marks": "89", "maximum_marks": "100"},
    ]}).status_code == 422

    changed = {**PROFILE, "marks": [{"subject": "Mathematics", "marks": "91", "maximum_marks": "100"}]}
    assert client.put(profile, headers=student, json=changed).status_code == 200
    assert client.get(profile, headers=student).json()["marks"][0]["marks"] == "91.00"
    assert client.post(guardian, headers=admin, json={"granted": False}).status_code == 200
    assert client.get(profile, headers=student).status_code == 403


def test_browser_can_preflight_profile_update(app_client):
    client, _, _ = app_client
    response = client.options("/api/v1/me/profile", headers={
        "Origin": "http://localhost:5173",
        "Access-Control-Request-Method": "PUT",
        "Access-Control-Request-Headers": "authorization,content-type",
    })
    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == "http://localhost:5173"
