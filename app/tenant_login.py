from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID

from pwdlib import PasswordHash

from .tenant_auth import TenantPrincipal, create_tenant_access_token
from .tenant_db import TenantContext, TenantDatabase


class TenantAuthenticationFailed(ValueError):
    """Credentials, tenant membership, or account status is invalid."""


@dataclass(frozen=True)
class TenantLoginResult:
    access_token: str
    token_type: str
    principal: TenantPrincipal


_password_hash = PasswordHash.recommended()
# A fixed dummy hash reduces the username/membership timing difference.
_dummy_password_hash = _password_hash.hash("golden-mind-ai-invalid-login-dummy")


async def authenticate_tenant_member(
    database: TenantDatabase,
    *,
    username: str,
    password: str,
    tenant_id: str,
) -> TenantLoginResult:
    """Authenticate a user only against an active membership in the selected tenant.

    The tenant id is an untrusted selector, never an authorization claim.
    Membership, user status, and tenant status are verified together in PostgreSQL.
    The narrow lookup uses an explicit platform context because login happens
    before a tenant principal exists; the query is still constrained to one
    normalized tenant UUID and returns only the selected membership.
    """
    if not isinstance(username, str) or not 1 <= len(username.strip()) <= 64:
        raise TenantAuthenticationFailed("Invalid username or password")
    if not isinstance(password, str) or not password:
        raise TenantAuthenticationFailed("Invalid username or password")
    try:
        normalized_tenant_id = str(UUID(tenant_id))
    except (ValueError, TypeError, AttributeError) as exc:
        raise TenantAuthenticationFailed("Invalid username or password") from exc

    async with database.tenant_transaction(
        TenantContext(tenant_id=None, platform_admin=True)
    ) as connection:
        row = await connection.fetchrow(
            """
            SELECT u.id AS user_id, u.password_hash, u.disabled,
                   tm.tenant_id, tm.role
            FROM users AS u
            JOIN tenant_memberships AS tm ON tm.user_id = u.id
            JOIN tenants AS t ON t.id = tm.tenant_id
            WHERE lower(u.username) = lower($1)
              AND tm.tenant_id = $2::uuid
              AND tm.status = 'active'
              AND u.disabled = FALSE
              AND t.status = 'active'
            LIMIT 1
            """,
            username.strip(),
            normalized_tenant_id,
        )

    if row is None:
        _password_hash.verify(password, _dummy_password_hash)
        raise TenantAuthenticationFailed("Invalid username or password")
    try:
        password_valid = _password_hash.verify(password, row["password_hash"])
    except (ValueError, TypeError):
        password_valid = False
    if not password_valid:
        raise TenantAuthenticationFailed("Invalid username or password")

    user_id = str(row["user_id"])
    verified_tenant_id = str(row["tenant_id"])
    role = row["role"]
    token = create_tenant_access_token(user_id, verified_tenant_id, role)
    from .tenant_auth import decode_tenant_access_token

    principal = decode_tenant_access_token(token)
    return TenantLoginResult(
        access_token=token,
        token_type="bearer",
        principal=principal,
    )
