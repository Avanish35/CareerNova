from datetime import datetime, timedelta, timezone
from pathlib import Path
from uuid import uuid4

import jwt
import pytest
from alembic import command
from alembic.config import Config
from cryptography.hazmat.primitives.asymmetric import ec
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, inspect
from sqlalchemy.orm import Session

from app.config import Settings
from app.main import create_app
from app.models import User
from app.profile_routes import database_session

PROJECT = "https://careernova.example.com"
ISSUER = f"{PROJECT}/auth/v1"

@pytest.fixture
def app_client(tmp_path, monkeypatch):
    database_url = "sqlite:///" + (tmp_path / "phase2.db").as_posix()
    monkeypatch.setenv("DATABASE_URL", database_url)
    migration = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
    command.upgrade(migration, "head")
    command.check(migration)

    engine = create_engine(database_url)
    app = create_app(Settings(supabase_url=PROJECT), probe=lambda: None)
    key = ec.generate_private_key(ec.SECP256R1())
    algorithm = jwt.algorithms.ECAlgorithm(jwt.algorithms.ECAlgorithm.SHA256)
    public_jwk = algorithm.to_jwk(key.public_key(), as_dict=True)
    public_jwk.update(kid="signing-key", alg="ES256", use="sig")
    monkeypatch.setattr(app.state.verifier.keys, "fetch_data", lambda: {"keys": [public_jwk]})

    def session():
        with Session(engine) as database:
            yield database

    def headers(subject=None, *, signing_key=key, **claims):
        now = datetime.now(timezone.utc)
        payload = {
            "iss": ISSUER, "aud": "authenticated", "sub": str(subject or uuid4()), "iat": now,
            "exp": now + timedelta(minutes=5), "role": "authenticated", "session_id": str(uuid4()),
            **claims,
        }
        token = jwt.encode(payload, signing_key, algorithm="ES256", headers={"kid": "signing-key"})
        return {"Authorization": f"Bearer {token}"}

    app.dependency_overrides[database_session] = session
    try:
        with TestClient(app) as client:
            yield client, engine, headers
    finally:
        command.downgrade(migration, "base")
        assert "users" not in inspect(engine).get_table_names()
        engine.dispose()
