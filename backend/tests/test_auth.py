from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import decrypt_secret, encrypt_secret
from app.models.audit_event import AuditEvent


def test_register_login_and_me_flow(client: TestClient, db_session: Session) -> None:
    register_resp = client.post(
        "/api/v1/auth/register",
        json={
            "email": "Alex.Fresher@Example.com",
            "full_name": "Alex Fresher",
            "password": "StrongPassword123!",
        },
    )
    assert register_resp.status_code == 201
    reg_data = register_resp.json()
    assert reg_data["token_type"] == "bearer"
    assert reg_data["user"]["email"] == "alex.fresher@example.com"
    assert "hashed_password" not in reg_data["user"]

    token = reg_data["access_token"]
    me_resp = client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert me_resp.status_code == 200
    assert me_resp.json()["full_name"] == "Alex Fresher"

    login_resp = client.post(
        "/api/v1/auth/login",
        json={
            "email": "alex.fresher@example.com",
            "password": "StrongPassword123!",
        },
    )
    assert login_resp.status_code == 200
    assert login_resp.json()["user"]["id"] == reg_data["user"]["id"]

    events = db_session.scalars(select(AuditEvent)).all()
    actions = [event.action for event in events]
    assert "auth.register" in actions
    assert "auth.login" in actions


def test_duplicate_email_returns_conflict(client: TestClient) -> None:
    payload = {
        "email": "dup@example.com",
        "full_name": "Dup User",
        "password": "StrongPassword123!",
    }
    first = client.post("/api/v1/auth/register", json=payload)
    assert first.status_code == 201
    second = client.post("/api/v1/auth/register", json=payload)
    assert second.status_code == 409


def test_invalid_login_and_unauthenticated_access_blocked(client: TestClient) -> None:
    client.post(
        "/api/v1/auth/register",
        json={
            "email": "user@example.com",
            "full_name": "Real User",
            "password": "StrongPassword123!",
        },
    )

    bad_login = client.post(
        "/api/v1/auth/login",
        json={"email": "user@example.com", "password": "WrongPassword!"},
    )
    assert bad_login.status_code == 401

    no_auth = client.get("/api/v1/auth/me")
    assert no_auth.status_code == 401

    bad_token = client.get(
        "/api/v1/auth/me",
        headers={"Authorization": "Bearer not-a-valid-jwt"},
    )
    assert bad_token.status_code == 401


def test_secret_encryption_roundtrip() -> None:
    secret = "ya29.mock-oauth-refresh-token"
    encrypted = encrypt_secret(secret)
    assert encrypted != secret
    assert decrypt_secret(encrypted) == secret
