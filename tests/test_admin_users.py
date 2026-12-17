import pytest
from fastapi.testclient import TestClient

import app.api as api
from app.auth import create_access_token, role_scopes
from app.users import UserStore


@pytest.fixture(autouse=True)
def _jwt_secret(monkeypatch):
    monkeypatch.setenv("GMAI_JWT_SECRET", "test-secret-for-golden-mind-ai-auth-tests-32bytes")


def _headers(scopes: list[str]) -> dict[str, str]:
    token = create_access_token("platform-root", scopes)
    return {"Authorization": f"Bearer {token}"}


def test_platform_super_admin_is_distinct_from_tenant_admin():
    assert "super_admin" in role_scopes("super_admin")
    assert "admin" in role_scopes("super_admin")
    assert "super_admin" not in role_scopes("tenant_admin")
    assert "admin" not in role_scopes("tenant_admin")
    assert "admin" not in role_scopes("admin")


def test_user_store_records_tenant_and_audits_disable(tmp_path, monkeypatch):
    monkeypatch.setenv("GMAI_ADMIN_USERNAME", "platform-root")
    monkeypatch.setenv("GMAI_ADMIN_PASSWORD", "bootstrap-password-that-is-long")
    store = UserStore(str(tmp_path / "users.db"))
    store.create_tenant("tenant-a", "Tenant A", actor="platform-root")
    store.create_user(
        "trader-a",
        "a-very-long-password-123",
        "trader",
        tenant_id="tenant-a",
        actor="platform-root",
    )
    users = {user["username"]: user for user in store.list_users()}
    assert users["trader-a"] == {
        "username": "trader-a",
        "role": "trader",
        "disabled": False,
        "tenant_id": "tenant-a",
    }
    assert users["platform-root"]["role"] == "super_admin"
    assert store.disable_user("trader-a", actor="platform-root") is True
    assert store.authenticate("trader-a", "a-very-long-password-123") is None
    with pytest.raises(ValueError, match="Super Admin"):
        store.disable_user("platform-root", actor="platform-root")


def test_super_admin_can_create_and_disable_tenant_users(monkeypatch, tmp_path):
    store = UserStore(str(tmp_path / "users.db"))
    monkeypatch.setattr(api, "_persistent_user_store", lambda: store)
    client = TestClient(api.app)
    headers = _headers(["read", "trade", "admin", "super_admin"])

    tenant = client.post(
        "/admin/tenants",
        headers=headers,
        json={"tenant_id": "tenant-a", "name": "Tenant A"},
    )
    assert tenant.status_code == 201
    assert client.get("/admin/tenants", headers=headers).json()["tenants"][0]["tenant_id"] == "tenant-a"

    created = client.post(
        "/admin/users",
        headers=headers,
        json={
            "username": "tenant-a-trader",
            "password": "a-very-long-password-123",
            "role": "trader",
            "tenant_id": "tenant-a",
        },
    )
    assert created.status_code == 201
    assert created.json()["tenant_id"] == "tenant-a"

    listed = client.get("/admin/users", headers=headers)
    assert listed.status_code == 200
    assert listed.json()["users"][0]["username"] == "tenant-a-trader"
    assert "password_hash" not in listed.text

    reset = client.post(
        "/admin/users/tenant-a-trader/password",
        headers=headers,
        json={"password": "a-different-long-password-456"},
    )
    assert reset.status_code == 200
    assert store.authenticate("tenant-a-trader", "a-very-long-password-123") is None
    assert store.authenticate("tenant-a-trader", "a-different-long-password-456") is not None

    audit = client.get("/admin/audit", headers=headers)
    assert audit.status_code == 200
    assert {event["action"] for event in audit.json()["events"]} >= {
        "user.created",
        "user.password_reset",
    }

    disabled = client.post("/admin/users/tenant-a-trader/disable", headers=headers)
    assert disabled.status_code == 200
    assert store.authenticate("tenant-a-trader", "a-different-long-password-456") is None


def test_tenant_admin_cannot_manage_platform_users(monkeypatch, tmp_path):
    store = UserStore(str(tmp_path / "users.db"))
    monkeypatch.setattr(api, "_persistent_user_store", lambda: store)
    client = TestClient(api.app)
    headers = _headers(["read", "tenant_admin"])

    response = client.get("/admin/users", headers=headers)
    assert response.status_code == 403

    response = client.post(
        "/admin/users",
        headers=headers,
        json={
            "username": "attacker",
            "password": "a-very-long-password-123",
            "role": "viewer",
            "tenant_id": "tenant-a",
        },
    )
    assert response.status_code == 403

def test_disabling_user_invalidates_existing_access_token(monkeypatch, tmp_path):
    import app.auth as auth

    store = UserStore(str(tmp_path / "users.db"))
    store.create_tenant("tenant-r", "Tenant R", actor="platform-root")
    store.create_user(
        "revoked-trader",
        "a-very-long-password-123",
        "trader",
        tenant_id="tenant-r",
    )
    monkeypatch.setattr(auth, "get_user_store", lambda: store)
    token = create_access_token(
        "revoked-trader",
        ["read", "trade"],
        role="trader",
        tenant_id="tenant-r",
    )
    client = TestClient(api.app)
    headers = {"Authorization": f"Bearer {token}"}

    assert client.get("/protected/ping", headers=headers).status_code == 200
    assert store.disable_user("revoked-trader", actor="platform-root") is True
    assert client.get("/protected/ping", headers=headers).status_code == 401

def test_bootstrap_identity_change_demotes_old_super_admin(tmp_path, monkeypatch):
    path = str(tmp_path / "users.db")
    monkeypatch.setenv("GMAI_ADMIN_USERNAME", "first-root")
    monkeypatch.setenv("GMAI_ADMIN_PASSWORD", "first-root-password-long")
    first = UserStore(path)
    assert first.get_user("first-root")["role"] == "super_admin"

    monkeypatch.setenv("GMAI_ADMIN_USERNAME", "second-root")
    monkeypatch.setenv("GMAI_ADMIN_PASSWORD", "second-root-password-long")
    second = UserStore(path)
    assert second.get_user("first-root")["role"] == "viewer"
    assert second.get_user("second-root")["role"] == "super_admin"

def test_password_reset_invalidates_existing_access_token(monkeypatch, tmp_path):
    import app.auth as auth

    store = UserStore(str(tmp_path / "users.db"))
    store.create_tenant("tenant-p", "Tenant P", actor="platform-root")
    store.create_user(
        "password-reset-user",
        "original-long-password-123",
        "trader",
        tenant_id="tenant-p",
    )
    monkeypatch.setattr(auth, "get_user_store", lambda: store)
    token = create_access_token(
        "password-reset-user",
        ["read", "trade"],
        role="trader",
        tenant_id="tenant-p",
        token_version=0,
    )
    client = TestClient(api.app)
    headers = {"Authorization": f"Bearer {token}"}

    assert client.get("/protected/ping", headers=headers).status_code == 200
    assert store.reset_password(
        "password-reset-user",
        "replacement-long-password-456",
        actor="platform-root",
    ) is True
    assert client.get("/protected/ping", headers=headers).status_code == 401

def test_disabling_tenant_disables_all_members_and_revokes_tokens(monkeypatch, tmp_path):
    import app.auth as auth

    store = UserStore(str(tmp_path / "users.db"))
    store.create_tenant("tenant-z", "Tenant Z", actor="platform-root")
    store.create_user(
        "tenant-z-user",
        "tenant-z-long-password-123",
        "trader",
        tenant_id="tenant-z",
    )
    monkeypatch.setattr(auth, "get_user_store", lambda: store)
    token = create_access_token(
        "tenant-z-user",
        ["read", "trade"],
        role="trader",
        tenant_id="tenant-z",
        token_version=0,
    )
    client = TestClient(api.app)
    headers = {"Authorization": f"Bearer {token}"}

    assert client.get("/protected/ping", headers=headers).status_code == 200
    assert store.disable_tenant("tenant-z", actor="platform-root") is True
    assert store.authenticate("tenant-z-user", "tenant-z-long-password-123") is None
    assert client.get("/protected/ping", headers=headers).status_code == 401

def test_vercel_uses_postgres_user_store_for_tenant_login(monkeypatch, tmp_path):
    import app.auth as auth

    monkeypatch.setenv("VERCEL", "1")
    monkeypatch.setenv("DATABASE_URL", "postgresql://configured-in-test")
    monkeypatch.setenv("GMAI_ADMIN_USERNAME", "platform-root")
    monkeypatch.setenv("GMAI_ADMIN_PASSWORD", "platform-root-password-long")
    store = UserStore(str(tmp_path / "users.db"))
    store.create_tenant("tenant-v", "Tenant V", actor="platform-root")
    store.create_user(
        "vercel-tenant-user",
        "vercel-tenant-password-123",
        "trader",
        tenant_id="tenant-v",
    )
    monkeypatch.setattr(auth, "get_user_store", lambda: store)

    identity = auth.authenticate("vercel-tenant-user", "vercel-tenant-password-123")
    assert identity is not None
    assert identity["tenant_id"] == "tenant-v"
    token = create_access_token(
        identity["username"],
        role_scopes(identity["role"]),
        role=identity["role"],
        tenant_id=identity["tenant_id"],
        token_version=identity["token_version"],
    )
    client = TestClient(api.app)
    response = client.get(
        "/protected/ping",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 200

def test_super_admin_console_is_served_by_backend():
    client = TestClient(api.app)
    response = client.get("/admin")
    assert response.status_code == 200
    assert "GOLDEN MIND AI" in response.text
    assert "Tenantlar" in response.text
    assert "EMERGENCY STOP" in response.text

def test_bot_start_requires_server_worker_and_scalping_flags(monkeypatch):
    client = TestClient(api.app)
    headers = _headers(["read", "trade", "admin", "super_admin"])

    monkeypatch.setattr(api.settings, "run_trading_worker", False)
    monkeypatch.setattr(api.settings, "scalping_enabled", True)
    response = client.post("/bot/start", headers=headers, json={})
    assert response.status_code == 503
    assert "worker is disabled" in response.json()["detail"]

    monkeypatch.setattr(api.settings, "run_trading_worker", True)
    monkeypatch.setattr(api.settings, "scalping_enabled", False)
    response = client.post("/bot/start", headers=headers, json={})
    assert response.status_code == 403
    assert "Scalping strategy is disabled" in response.json()["detail"]

def test_bootstrap_password_rotation_revokes_old_super_admin_tokens(tmp_path, monkeypatch):
    path = str(tmp_path / "users.db")
    monkeypatch.setenv("GMAI_ADMIN_USERNAME", "rotating-root")
    monkeypatch.setenv("GMAI_ADMIN_PASSWORD", "first-admin-password-long")
    first = UserStore(path)
    before = first.get_user("rotating-root")
    token = create_access_token(
        "rotating-root",
        ["read", "trade", "admin", "super_admin"],
        role="super_admin",
        token_version=before["token_version"],
    )

    monkeypatch.setenv("GMAI_ADMIN_PASSWORD", "second-admin-password-long")
    second = UserStore(path)
    after = second.get_user("rotating-root")
    assert after["token_version"] == before["token_version"] + 1
    assert second.authenticate("rotating-root", "first-admin-password-long") is None
    assert second.authenticate("rotating-root", "second-admin-password-long") is not None

    import app.auth as auth
    monkeypatch.setattr(auth, "get_user_store", lambda: second)
    client = TestClient(api.app)
    response = client.get("/protected/ping", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 401

def test_emergency_stop_disarms_strategy_and_reset_never_auto_resumes(monkeypatch):
    from types import SimpleNamespace

    runner = SimpleNamespace(enabled=True)
    monkeypatch.setattr(api, "strategy_runner", runner)
    client = TestClient(api.app)
    headers = _headers(["read", "trade", "admin", "super_admin"])

    blocked_reset = client.post("/kill-switch/reset", headers=headers, json={})
    assert blocked_reset.status_code == 409
    assert runner.enabled is True

    stopped = client.post("/kill-switch/stop", headers=headers, json={})
    assert stopped.status_code == 200
    assert runner.enabled is False

    reset = client.post("/kill-switch/reset", headers=headers, json={})
    assert reset.status_code == 200
    assert runner.enabled is False
    assert reset.json()["bot_enabled"] is False
