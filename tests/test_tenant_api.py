from types import SimpleNamespace

from fastapi.testclient import TestClient

from app.api import app


TENANT = "b0b1c2d3-e4f5-4678-9012-123456789abc"
USER = "a0b1c2d3-e4f5-4678-9012-123456789abc"


class ConnectedDatabase:
    is_connected = True


def test_tenant_login_endpoint_fails_closed_without_database():
    app.state.tenant_database = None
    client = TestClient(app)  # Do not start the trading runtime in an HTTP auth unit test.
    response = client.post("/tenant/token", json={
        "username": "trader", "password": "secret", "tenant_id": TENANT
    })
    client.close()
    assert response.status_code == 503


def test_tenant_login_endpoint_returns_only_verified_identity(monkeypatch):
    import app.api as api

    async def fake_authenticate(database, *, username, password, tenant_id):
        assert database is not None and database.is_connected
        assert (username, password, tenant_id) == ("trader", "secret", TENANT)
        principal = SimpleNamespace(
            user_id=USER, tenant_id=TENANT, role="trader", scopes=("tenant:read", "trade")
        )
        return SimpleNamespace(access_token="signed-tenant-token", token_type="bearer", principal=principal)

    monkeypatch.setattr(api, "authenticate_tenant_member", fake_authenticate)
    app.state.tenant_database = ConnectedDatabase()
    client = TestClient(app)  # Lifespan/runtime startup is covered separately.
    response = client.post("/tenant/token", json={
        "username": "trader", "password": "secret", "tenant_id": TENANT
    })
    client.close()

    assert response.status_code == 200
    payload = response.json()
    assert payload["access_token"] == "signed-tenant-token"
    assert payload["tenant_id"] == TENANT
    assert payload["role"] == "trader"
    assert payload["scopes"] == ["tenant:read", "trade"]
    assert "password" not in payload


def test_tenant_login_endpoint_hides_credential_failure_details(monkeypatch):
    import app.api as api
    from app.tenant_login import TenantAuthenticationFailed

    async def reject(*args, **kwargs):
        raise TenantAuthenticationFailed("internal detail")

    monkeypatch.setattr(api, "authenticate_tenant_member", reject)
    app.state.tenant_database = ConnectedDatabase()
    client = TestClient(app)  # Avoid booting a broker runtime for this isolated route test.
    response = client.post("/tenant/token", json={
        "username": "trader", "password": "wrong", "tenant_id": TENANT
    })
    client.close()

    assert response.status_code == 401
    assert response.json()["detail"] == "Invalid username or password"
