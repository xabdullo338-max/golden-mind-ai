import pytest
import jwt

from app.auth import create_access_token
from app.tenant_auth import (
    InvalidTenantToken,
    ROLE_SCOPES,
    create_tenant_access_token,
    decode_tenant_access_token,
)


USER = "a0b1c2d3-e4f5-4678-9012-123456789abc"
TENANT = "b0b1c2d3-e4f5-4678-9012-123456789abc"
JWT_SECRET = "test-secret-for-golden-mind-ai-auth-tests-32bytes"


def test_tenant_token_is_bound_to_user_tenant_and_role(monkeypatch):
    monkeypatch.setenv("GMAI_JWT_SECRET", JWT_SECRET)
    token = create_tenant_access_token(USER, TENANT, "trader")
    principal = decode_tenant_access_token(token)

    assert principal.user_id == USER
    assert principal.tenant_id == TENANT
    assert principal.role == "trader"
    assert principal.allows("trade")
    assert not principal.allows("tenant:manage")
    assert principal.database_context.tenant_id == TENANT


def test_tenant_role_scopes_are_server_derived_not_token_supplied(monkeypatch):
    monkeypatch.setenv("GMAI_JWT_SECRET", JWT_SECRET)
    token = create_tenant_access_token(USER, TENANT, "viewer")
    claims = jwt.decode(
        token, JWT_SECRET, algorithms=["HS256"], options={"verify_exp": False}
    )
    claims["scopes"] = ["trade", "tenant:manage"]
    forged_scope_token = jwt.encode(claims, JWT_SECRET, algorithm="HS256")

    principal = decode_tenant_access_token(forged_scope_token)
    assert principal.scopes == ROLE_SCOPES["viewer"]
    assert not principal.allows("trade")
    assert not principal.allows("tenant:manage")


@pytest.mark.parametrize(
    "user_id,tenant_id,role",
    [
        ("not-a-uuid", TENANT, "trader"),
        (USER, "not-a-uuid", "trader"),
        (USER, TENANT, "admin"),
    ],
)
def test_tenant_token_rejects_invalid_identity_or_role(
    monkeypatch, user_id, tenant_id, role
):
    monkeypatch.setenv("GMAI_JWT_SECRET", JWT_SECRET)
    with pytest.raises(InvalidTenantToken):
        create_tenant_access_token(user_id, tenant_id, role)


def test_legacy_platform_token_cannot_be_used_as_tenant_token(monkeypatch):
    monkeypatch.setenv("GMAI_JWT_SECRET", JWT_SECRET)
    legacy = create_access_token("platform-admin", ["admin"])
    with pytest.raises(InvalidTenantToken):
        decode_tenant_access_token(legacy)


def test_tenant_token_rejects_wrong_issuer(monkeypatch):
    monkeypatch.setenv("GMAI_JWT_SECRET", JWT_SECRET)
    token = create_tenant_access_token(USER, TENANT, "viewer")
    claims = jwt.decode(
        token, JWT_SECRET, algorithms=["HS256"], options={"verify_exp": False}
    )
    claims["iss"] = "untrusted-issuer"
    tampered = jwt.encode(claims, JWT_SECRET, algorithm="HS256")
    with pytest.raises(InvalidTenantToken):
        decode_tenant_access_token(tampered)
