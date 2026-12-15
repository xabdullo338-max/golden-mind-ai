from __future__ import annotations

import hashlib
import secrets
from dataclasses import dataclass
from datetime import timedelta
from uuid import UUID

import asyncpg

from .tenant_db import TenantContext, TenantDatabase


INVITABLE_ROLES = frozenset({"tenant_admin", "trader", "viewer"})
DEFAULT_TTL_HOURS = 72
MAX_TTL_HOURS = 30 * 24


class InvitationError(ValueError):
    """Base class for safe invitation workflow errors."""


class InvalidInvitation(InvitationError):
    """The invitation is missing, expired, already used, or invalid."""


class InvitationPermissionDenied(InvitationError):
    """The actor is not allowed to issue the requested invitation."""


@dataclass(frozen=True)
class CreatedInvitation:
    invitation_id: str
    tenant_id: str
    role: str
    expires_at: str
    code: str


@dataclass(frozen=True)
class RedeemedInvitation:
    user_id: str
    tenant_id: str
    role: str


def hash_invitation_code(code: str) -> str:
    """Return a deterministic SHA-256 digest; plaintext codes are never stored."""
    if not isinstance(code, str):
        raise InvalidInvitation("Invalid invitation")
    normalized = code.strip()
    if len(normalized) < 32 or len(normalized) > 256:
        raise InvalidInvitation("Invalid invitation")
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


def validate_invitation_request(
    *, actor_role: str, target_tenant_id: str, requested_role: str, ttl_hours: int
) -> str:
    try:
        tenant_id = str(UUID(target_tenant_id))
    except (ValueError, TypeError, AttributeError) as exc:
        raise InvitationError("Invalid tenant id") from exc

    if requested_role not in INVITABLE_ROLES:
        raise InvitationError("Unsupported invitation role")
    if not 1 <= ttl_hours <= MAX_TTL_HOURS:
        raise InvitationError("Invitation lifetime must be between 1 hour and 30 days")
    if actor_role == "platform_admin":
        return tenant_id
    if actor_role == "tenant_admin" and requested_role in {"trader", "viewer"}:
        return tenant_id
    raise InvitationPermissionDenied("Actor cannot issue this invitation")


class InvitationService:
    """Atomic, one-time invitation issuance and redemption over PostgreSQL.

    The caller must authenticate the actor and pass the matching database
    context. This service never returns or stores password material.
    """

    def __init__(self, database: TenantDatabase):
        self.database = database

    async def create(
        self,
        *,
        context: TenantContext,
        actor_user_id: str,
        actor_role: str,
        tenant_id: str,
        requested_role: str,
        ttl_hours: int = DEFAULT_TTL_HOURS,
    ) -> CreatedInvitation:
        target_tenant = validate_invitation_request(
            actor_role=actor_role,
            target_tenant_id=tenant_id,
            requested_role=requested_role,
            ttl_hours=ttl_hours,
        )
        validated_context = context.validated()
        if actor_role == "platform_admin" and not validated_context.platform_admin:
            raise InvitationPermissionDenied(
                "Platform-admin invitations require an explicit platform context"
            )
        if actor_role != "platform_admin" and validated_context.platform_admin:
            raise InvitationPermissionDenied(
                "Tenant invitations cannot use platform-admin context"
            )
        if not validated_context.platform_admin and validated_context.tenant_id != target_tenant:
            raise InvitationPermissionDenied("Tenant context does not match target tenant")
        try:
            actor_id = str(UUID(actor_user_id))
        except (ValueError, TypeError, AttributeError) as exc:
            raise InvitationError("Invalid actor id") from exc

        code = secrets.token_urlsafe(32)
        token_hash = hash_invitation_code(code)
        async with self.database.tenant_transaction(context) as connection:
            tenant = await connection.fetchval(
                "SELECT id FROM tenants WHERE id = $1::uuid AND status = 'active'",
                target_tenant,
            )
            if tenant is None:
                raise InvitationError("Tenant is not active")
            invitation = await connection.fetchrow(
                """
                INSERT INTO invitations
                    (tenant_id, created_by, token_hash, role, expires_at)
                VALUES ($1::uuid, $2::uuid, $3, $4, now() + ($5::int * interval '1 hour'))
                RETURNING id, tenant_id, role, expires_at
                """,
                target_tenant,
                actor_id,
                token_hash,
                requested_role,
                ttl_hours,
            )
            await connection.execute(
                """
                INSERT INTO tenant_audit_events
                    (tenant_id, actor_user_id, event_type, resource_type, resource_id, metadata)
                VALUES ($1::uuid, $2::uuid, 'invitation.created', 'invitation', $3,
                        jsonb_build_object('role', $4, 'ttl_hours', $5))
                """,
                target_tenant,
                actor_id,
                str(invitation["id"]),
                requested_role,
                ttl_hours,
            )
        return CreatedInvitation(
            invitation_id=str(invitation["id"]),
            tenant_id=str(invitation["tenant_id"]),
            role=invitation["role"],
            expires_at=invitation["expires_at"].isoformat(),
            code=code,
        )

    async def redeem(
        self,
        *,
        code: str,
        username: str,
        password_hash: str,
        email: str | None = None,
    ) -> RedeemedInvitation:
        """Create identity + membership and consume the code in one transaction."""
        if not isinstance(username, str):
            raise InvitationError("Username must contain 3 to 64 characters")
        normalized_username = username.strip()
        if not 3 <= len(normalized_username) <= 64:
            raise InvitationError("Username must contain 3 to 64 characters")
        if not isinstance(password_hash, str) or len(password_hash) < 20:
            raise InvitationError("A valid precomputed password hash is required")
        if email is not None:
            if not isinstance(email, str):
                raise InvitationError("Invalid email")
            email = email.strip().lower() or None
            if email is not None and (
                len(email) > 254 or email.count("@") != 1
                or email.startswith("@") or email.endswith("@")
                or any(character.isspace() for character in email)
            ):
                raise InvitationError("Invalid email")
        digest = hash_invitation_code(code)

        # Invitation lookup is a narrowly scoped bootstrap operation. It uses
        # platform context only inside this transaction; the token hash is the
        # sole selector and no tenant-owned records are returned to the client.
        async with self.database.tenant_transaction(
            TenantContext(tenant_id=None, platform_admin=True)
        ) as connection:
            invitation = await connection.fetchrow(
                """
                SELECT id, tenant_id, role
                FROM invitations
                WHERE token_hash = $1
                  AND redeemed_at IS NULL
                  AND expires_at > now()
                FOR UPDATE
                """,
                digest,
            )
            if invitation is None:
                raise InvalidInvitation("Invitation is invalid or expired")
            tenant_id = str(invitation["tenant_id"])
            role = invitation["role"]
            if role not in INVITABLE_ROLES:
                raise InvalidInvitation("Invitation is invalid or expired")
            try:
                user = await connection.fetchrow(
                    """
                    INSERT INTO users (username, password_hash, email)
                    VALUES ($1, $2, $3)
                    RETURNING id
                    """,
                    normalized_username,
                    password_hash,
                    email,
                )
            except asyncpg.UniqueViolationError as exc:
                raise InvitationError("Username or email is already registered") from exc
            user_id = str(user["id"])
            await connection.execute(
                """
                INSERT INTO tenant_memberships (tenant_id, user_id, role)
                VALUES ($1::uuid, $2::uuid, $3)
                """,
                tenant_id,
                user_id,
                role,
            )
            result = await connection.execute(
                """
                UPDATE invitations
                SET redeemed_at = now(), redeemed_by = $2::uuid
                WHERE id = $1::uuid AND redeemed_at IS NULL AND expires_at > now()
                """,
                str(invitation["id"]),
                user_id,
            )
            if result != "UPDATE 1":
                # Raising rolls back user + membership creation as well.
                raise InvalidInvitation("Invitation is invalid or expired")
            await connection.execute(
                """
                INSERT INTO tenant_audit_events
                    (tenant_id, actor_user_id, event_type, resource_type, resource_id)
                VALUES ($1::uuid, $2::uuid, 'invitation.redeemed', 'user', $2)
                """,
                tenant_id,
                user_id,
            )
        return RedeemedInvitation(user_id=user_id, tenant_id=tenant_id, role=role)
