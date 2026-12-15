from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID

import jwt
from jwt.exceptions import InvalidTokenError

from .auth import _secret
from .tenant_db import InvalidTenantContext, TenantContext


TENANT_TOKEN_TYPE = "tenant_access"
TENANT_TOKEN_ISSUER = "golden-mind-ai"

ROLE_SCOPES: dict[str, tuple[str, ...]] = {
    "tenant_admin": (
        "tenant:read",
        "tenant:manage",
        "broker:read",
        "broker:manage",
        "strategy:read",
        "strategy:manage",
        "bot:read",
        "bot:manage",
        "trade",
    ),
    "trader": (
        "tenant:read",
        "broker:read",
        "strategy:read",
        "bot:read",
        "trade",
    ),
    "viewer": (
        "tenant:read",
        "broker:read",
        "strategy:read",
        "bot:read",
    ),
}


class InvalidTenantToken(ValueError):
    pass


@dataclass(frozen=True)
class TenantPrincipal:
    user_id: str
    tenant_id: str
    role: str
    scopes: tuple[str, ...]

    @property
    def database_context(self) -> TenantContext:
        return TenantContext(tenant_id=self.tenant_id).validated()

    def allows(self, scope: str) -> bool:
        return scope in self.scopes


def _uuid(value: object, field: str) -> str:
    try:
        return str(UUID(str(value)))
    except (ValueError, TypeError, AttributeError) as exc:
        raise InvalidTenantToken(f"{field} must be a valid UUID") from exc


def create_tenant_access_token(
    user_id: str, tenant_id: str, role: str, minutes: int = 30
) -> str:
    """Issue a tenant-bound token; platform-admin tokens use a separate flow."""
    normalized_user_id = _uuid(user_id, "user_id")
    normalized_tenant_id = _uuid(tenant_id, "tenant_id")
    if role not in ROLE_SCOPES:
        raise InvalidTenantToken("Unsupported tenant role")
    if not 1 <= minutes <= 60:
        raise InvalidTenantToken("Tenant token lifetime must be 1..60 minutes")

    from datetime import UTC, datetime, timedelta

    now = datetime.now(UTC)
    return jwt.encode(
        {
            "iss": TENANT_TOKEN_ISSUER,
            "typ": TENANT_TOKEN_TYPE,
            "sub": normalized_user_id,
            "user_id": normalized_user_id,
            "tenant_id": normalized_tenant_id,
            "membership_role": role,
            "scopes": list(ROLE_SCOPES[role]),
            "iat": now,
            "exp": now + timedelta(minutes=minutes),
        },
        _secret(),
        algorithm="HS256",
    )


def decode_tenant_access_token(token: str) -> TenantPrincipal:
    try:
        claims = jwt.decode(
            token,
            _secret(),
            algorithms=["HS256"],
            issuer=TENANT_TOKEN_ISSUER,
            options={"require": ["exp", "iat", "iss", "sub"]},
        )
        if claims.get("typ") != TENANT_TOKEN_TYPE:
            raise InvalidTenantToken("Wrong token type")
        user_id = _uuid(claims.get("user_id", claims.get("sub")), "user_id")
        tenant_id = _uuid(claims.get("tenant_id"), "tenant_id")
        if claims.get("sub") != user_id:
            raise InvalidTenantToken("Subject and user_id do not match")
        role = claims.get("membership_role")
        if role not in ROLE_SCOPES:
            raise InvalidTenantToken("Unsupported tenant role")
        # Never trust caller-supplied scopes: derive them from the signed role.
        return TenantPrincipal(
            user_id=user_id,
            tenant_id=tenant_id,
            role=role,
            scopes=ROLE_SCOPES[role],
        )
    except InvalidTenantToken:
        raise
    except (InvalidTokenError, InvalidTenantContext, KeyError, TypeError) as exc:
        raise InvalidTenantToken("Invalid or expired tenant token") from exc
