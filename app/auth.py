from __future__ import annotations

import hmac
import os
import sqlite3
import psycopg
from datetime import UTC, datetime, timedelta
from typing import Annotated

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from jwt.exceptions import InvalidTokenError

from .users import get_user_store

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/token")


def _secret() -> str:
    value = os.getenv("GMAI_JWT_SECRET", "").strip()
    if not value:
        raise RuntimeError("GMAI_JWT_SECRET is not configured")
    if len(value.encode("utf-8")) < 32:
        raise RuntimeError("GMAI_JWT_SECRET must be at least 32 bytes")
    return value


def create_access_token(
    subject: str,
    scopes: list[str],
    minutes: int = 30,
    *,
    role: str | None = None,
    tenant_id: str | None = None,
    token_version: int | None = None,
) -> str:
    now = datetime.now(UTC)
    claims = {
        "sub": subject,
        "scopes": scopes,
        "iat": now,
        "exp": now + timedelta(minutes=minutes),
    }
    if role:
        claims["role"] = role
    if tenant_id:
        claims["tenant_id"] = tenant_id
    if token_version is not None:
        claims["token_version"] = token_version
    return jwt.encode(claims, _secret(), algorithm="HS256")


def role_scopes(role: str) -> list[str]:
    return {
        # Only the platform Super Admin can access global account/execution endpoints.
        "super_admin": ["read", "trade", "admin", "super_admin"],
        "tenant_admin": ["read", "tenant_admin"],
        # Legacy admin accounts are not platform admins.
        "admin": ["read", "tenant_admin"],
        "trader": ["read", "trade"],
        "viewer": ["read"],
    }.get(role, [])


def current_user(token: Annotated[str, Depends(oauth2_scheme)]) -> dict:
    exc = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Invalid or expired token",
    )
    try:
        payload = jwt.decode(token, _secret(), algorithms=["HS256"])
    except InvalidTokenError as e:
        raise exc from e
    subject = payload.get("sub")
    if not subject:
        raise exc

    # Tokens issued by the current login flow carry role claims. Re-check the
    # durable identity on each request so disabling a user or changing their
    # role invalidates already-issued tokens immediately.
    if payload.get("role"):
        if os.getenv("VERCEL") == "1" and not os.getenv("DATABASE_URL", "").strip():
            env_username = os.getenv("GMAI_ADMIN_USERNAME", "").strip()
            if subject != env_username or payload.get("role") != "super_admin":
                raise exc
        else:
            try:
                identity = get_user_store().get_user(subject)
            except (OSError, RuntimeError, ValueError, sqlite3.Error, psycopg.Error) as error:
                raise HTTPException(
                    status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                    detail="Authentication storage is unavailable",
                ) from error
            if (
                identity is None
                or identity["disabled"]
                or identity["role"] != payload.get("role")
                or identity.get("tenant_id") != payload.get("tenant_id")
                or identity.get("token_version", 0) != payload.get("token_version", 0)
            ):
                raise exc
    return payload



def decode_access_token(token: str) -> dict:
    payload = jwt.decode(token, _secret(), algorithms=["HS256"])
    subject = payload.get("sub")
    if not subject:
        raise InvalidTokenError("missing subject")
    if payload.get("role"):
        if os.getenv("VERCEL") == "1" and not os.getenv("DATABASE_URL", "").strip():
            env_username = os.getenv("GMAI_ADMIN_USERNAME", "").strip()
            if subject != env_username or payload.get("role") != "super_admin":
                raise InvalidTokenError("identity is no longer active")
        else:
            identity = get_user_store().get_user(subject)
            if (
                identity is None
                or identity["disabled"]
                or identity["role"] != payload.get("role")
                or identity.get("tenant_id") != payload.get("tenant_id")
                or identity.get("token_version", 0) != payload.get("token_version", 0)
            ):
                raise InvalidTokenError("identity is no longer active")
    return payload

def require_scope(scope: str):
    def dependency(user: Annotated[dict, Depends(current_user)]) -> dict:
        if scope not in user.get("scopes", []):
            raise HTTPException(status_code=403, detail=f"Missing scope: {scope}")
        return user

    return dependency


def authenticate(username: str, password: str) -> dict | None:
    # Vercel instances are ephemeral and may be recreated between requests.
    # Use the deployment environment for the primary admin account instead of
    # relying on a mutable SQLite file for authentication.
    env_username = os.getenv("GMAI_ADMIN_USERNAME", "").strip()
    env_password = os.getenv("GMAI_ADMIN_PASSWORD", "")
    try:
        if env_username and env_password:
            if hmac.compare_digest(username.strip(), env_username) and hmac.compare_digest(
                password, env_password
            ):
                if os.getenv("VERCEL") == "1" and not os.getenv("DATABASE_URL", "").strip():
                    return {
                        "username": env_username,
                        "role": "super_admin",
                        "disabled": False,
                        "tenant_id": None,
                        "token_version": 0,
                    }
                # The persistent store supplies token versions and tenant claims.
                identity = get_user_store().get_user(env_username)
                if identity and identity["role"] == "super_admin" and not identity["disabled"]:
                    return identity
                return None

        if os.getenv("VERCEL") != "1" or os.getenv("DATABASE_URL", "").strip():
            return get_user_store().authenticate(username, password)
        return None
    except (OSError, RuntimeError, ValueError, sqlite3.Error, psycopg.Error) as error:
        raise RuntimeError("Authentication storage is unavailable") from error
