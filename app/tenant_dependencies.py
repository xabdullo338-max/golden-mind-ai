from __future__ import annotations

from typing import AsyncIterator

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from .tenant_auth import (
    TenantPrincipal,
    decode_tenant_access_token,
    InvalidTenantToken,
    ROLE_SCOPES,
)
from .tenant_db import TenantDatabase, TenantDatabaseUnavailable

_bearer = HTTPBearer(auto_error=False)


async def current_tenant_principal(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
) -> AsyncIterator[TenantPrincipal]:
    """Revalidate membership on every request and hold an RLS-scoped transaction.

    Tenant handlers that need SQL must use request.state.tenant_connection. The
    yielded connection stays inside the transaction until the response finishes,
    so transaction-local RLS settings cannot leak back into the pool.
    """
    unauthorized = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Invalid or expired tenant session",
        headers={"WWW-Authenticate": "Bearer"},
    )
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise unauthorized
    try:
        token_principal = decode_tenant_access_token(credentials.credentials)
    except InvalidTenantToken as exc:
        raise unauthorized from exc

    database: TenantDatabase | None = getattr(request.app.state, "tenant_database", None)
    if database is None or not database.is_connected:
        raise HTTPException(status_code=503, detail="Tenant database is unavailable")

    try:
        async with database.tenant_transaction(token_principal.database_context) as connection:
            row = await connection.fetchrow(
                """
                SELECT tm.role
                FROM tenant_memberships AS tm
                JOIN users AS u ON u.id = tm.user_id
                JOIN tenants AS t ON t.id = tm.tenant_id
                WHERE tm.tenant_id = $1::uuid
                  AND tm.user_id = $2::uuid
                  AND tm.status = 'active'
                  AND u.disabled = FALSE
                  AND t.status = 'active'
                LIMIT 1
                """,
                token_principal.tenant_id,
                token_principal.user_id,
            )
            if row is None or row["role"] not in ROLE_SCOPES:
                raise unauthorized
            principal = TenantPrincipal(
                user_id=token_principal.user_id,
                tenant_id=token_principal.tenant_id,
                role=row["role"],
                scopes=ROLE_SCOPES[row["role"]],
            )
            request.state.tenant_connection = connection
            request.state.tenant_principal = principal
            yield principal
    except TenantDatabaseUnavailable as exc:
        raise HTTPException(status_code=503, detail="Tenant database is unavailable") from exc


def require_tenant_scope(scope: str):
    async def dependency(
        principal: TenantPrincipal = Depends(current_tenant_principal),
    ) -> TenantPrincipal:
        if scope not in principal.scopes:
            raise HTTPException(status_code=403, detail=f"Missing tenant scope: {scope}")
        return principal

    return dependency
