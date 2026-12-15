import os
from fastapi.testclient import TestClient
from app.api import app
from app.auth import create_access_token

def test_token_round_trip(monkeypatch):
    monkeypatch.setenv("GMAI_JWT_SECRET", "test-secret-for-golden-mind-ai-auth-tests-32bytes")
    token = create_access_token("admin", ["read"])
    client = TestClient(app)
    response = client.get("/protected/ping", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 200

def test_missing_token_is_rejected():
    client = TestClient(app)
    response = client.get("/protected/ping")
    assert response.status_code == 401


def test_short_jwt_secret_is_rejected(monkeypatch):
    import pytest
    from app.auth import create_access_token

    monkeypatch.setenv("GMAI_JWT_SECRET", "short-secret")
    with pytest.raises(RuntimeError, match="at least 32 bytes"):
        create_access_token("admin", ["read"])


def test_tenant_token_is_rejected_by_legacy_global_api(monkeypatch):
    from app.tenant_auth import create_tenant_access_token

    monkeypatch.setenv("GMAI_JWT_SECRET", "test-secret-for-golden-mind-ai-auth-tests-32bytes")
    tenant_token = create_tenant_access_token(
        "a0b1c2d3-e4f5-4678-9012-123456789abc",
        "b0b1c2d3-e4f5-4678-9012-123456789abc",
        "trader",
    )
    client = TestClient(app)
    response = client.get(
        "/protected/ping", headers={"Authorization": f"Bearer {tenant_token}"}
    )
    assert response.status_code == 401


def test_tenant_token_is_rejected_by_legacy_decoder(monkeypatch):
    import pytest
    from jwt.exceptions import InvalidTokenError
    from app.auth import decode_access_token
    from app.tenant_auth import create_tenant_access_token

    monkeypatch.setenv("GMAI_JWT_SECRET", "test-secret-for-golden-mind-ai-auth-tests-32bytes")
    tenant_token = create_tenant_access_token(
        "a0b1c2d3-e4f5-4678-9012-123456789abc",
        "b0b1c2d3-e4f5-4678-9012-123456789abc",
        "viewer",
    )
    with pytest.raises(InvalidTokenError, match="tenant token"):
        decode_access_token(tenant_token)
