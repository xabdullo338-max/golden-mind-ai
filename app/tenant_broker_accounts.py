from __future__ import annotations

import re
from dataclasses import dataclass
from uuid import UUID

from .secret_vault import BrokerCredential, SecretVault, SecretVaultError
from .tenant_db import TenantContext, TenantDatabase


class BrokerAccountError(ValueError):
    pass


@dataclass(frozen=True)
class BrokerAccountMetadata:
    account_id: str
    tenant_id: str
    broker: str
    label: str
    environment: str
    status: str
    api_key_fingerprint: str | None


class TenantBrokerAccountService:
    """Tenant-scoped encrypted credential persistence.

    All methods use TenantDatabase transactions (and therefore RLS). Raw
    credentials are only returned by get_runtime_credential(), intended for
    the server-side broker-worker boundary; never serialize that result.
    """

    def __init__(self, database: TenantDatabase, vault: SecretVault | None = None):
        self.database = database
        self.vault = vault or SecretVault()

    @staticmethod
    def _uuid(value: str, field: str) -> str:
        try:
            return str(UUID(value))
        except (ValueError, TypeError, AttributeError) as exc:
            raise BrokerAccountError(f"Invalid {field}") from exc

    @staticmethod
    def _validate_label(label: str) -> str:
        value = label.strip() if isinstance(label, str) else ""
        if not 1 <= len(value) <= 80:
            raise BrokerAccountError("Account label must contain 1 to 80 characters")
        return value

    @staticmethod
    def _validate_credentials(api_key: str, api_secret: str) -> None:
        if not isinstance(api_key, str) or not isinstance(api_secret, str):
            raise BrokerAccountError("Binance API credentials are required")
        # Binance keys are alphanumeric; reject whitespace/control characters
        # and unreasonable input before encrypting or persisting.
        if not 16 <= len(api_key) <= 256 or not re.fullmatch(r"[A-Za-z0-9_-]+", api_key):
            raise BrokerAccountError("Invalid Binance API key format")
        if not 16 <= len(api_secret) <= 256 or not re.fullmatch(r"[A-Za-z0-9_-]+", api_secret):
            raise BrokerAccountError("Invalid Binance API secret format")

    async def create(
        self, *, context: TenantContext, actor_user_id: str, label: str,
        environment: str, api_key: str, api_secret: str,
    ) -> BrokerAccountMetadata:
        validated = context.validated()
        if validated.platform_admin or not validated.tenant_id:
            raise BrokerAccountError("A tenant context is required")
        actor_id = self._uuid(actor_user_id, "actor id")
        clean_label = self._validate_label(label)
        mode = environment.upper() if isinstance(environment, str) else ""
        # LIVE credential onboarding is deliberately unavailable in this phase.
        if mode not in {"PAPER", "TESTNET"}:
            raise BrokerAccountError("Only PAPER and TESTNET accounts are permitted")
        self._validate_credentials(api_key, api_secret)
        try:
            key_ciphertext = self.vault.encrypt(api_key)
            secret_ciphertext = self.vault.encrypt(api_secret)
            fingerprint = self.vault.fingerprint(api_key)
        except SecretVaultError as exc:
            raise BrokerAccountError("Credentials could not be encrypted") from exc
        async with self.database.tenant_transaction(validated) as conn:
            row = await conn.fetchrow(
                """
                INSERT INTO broker_accounts
                    (tenant_id, broker, label, environment, api_key_ciphertext,
                     api_secret_ciphertext, api_key_fingerprint, created_by)
                VALUES ($1::uuid, 'BINANCE_SPOT', $2, $3, $4, $5, $6, $7::uuid)
                RETURNING id, tenant_id, broker, label, environment, status,
                          api_key_fingerprint
                """,
                validated.tenant_id, clean_label, mode, key_ciphertext,
                secret_ciphertext, fingerprint, actor_id,
            )
        return self._metadata(row)

    async def create_paper_account(
        self, *, context: TenantContext, actor_user_id: str, label: str,
    ) -> BrokerAccountMetadata:
        """Create a simulated account with no exchange credentials."""
        validated = context.validated()
        if validated.platform_admin or not validated.tenant_id:
            raise BrokerAccountError("A tenant context is required")
        actor_id = self._uuid(actor_user_id, "actor id")
        clean_label = self._validate_label(label)
        async with self.database.tenant_transaction(validated) as conn:
            row = await conn.fetchrow(
                """
                INSERT INTO broker_accounts
                    (tenant_id, broker, label, environment, status,
                     api_key_ciphertext, api_secret_ciphertext,
                     api_key_fingerprint, created_by)
                VALUES ($1::uuid, 'BINANCE_SPOT', $2, 'PAPER', 'verified',
                        NULL, NULL, NULL, $3::uuid)
                RETURNING id, tenant_id, broker, label, environment, status,
                          api_key_fingerprint
                """,
                validated.tenant_id, clean_label, actor_id,
            )
            await conn.execute(
                """
                INSERT INTO tenant_audit_events
                    (tenant_id, actor_user_id, event_type, resource_type, resource_id, metadata)
                VALUES ($1::uuid, $2::uuid, 'broker.paper_account_created',
                        'broker_account', $3, '{}'::jsonb)
                """,
                validated.tenant_id, actor_id, str(row["id"]),
            )
        return self._metadata(row)

    async def list_metadata(self, *, context: TenantContext) -> list[BrokerAccountMetadata]:
        validated = context.validated()
        if validated.platform_admin:
            raise BrokerAccountError("Tenant context is required")
        async with self.database.tenant_transaction(validated) as conn:
            rows = await conn.fetch(
                """
                SELECT id, tenant_id, broker, label, environment, status,
                       api_key_fingerprint
                FROM broker_accounts ORDER BY created_at DESC
                """
            )
        return [self._metadata(row) for row in rows]


    async def get_pending_testnet_credential(
        self, *, context: TenantContext, account_id: str,
    ) -> BrokerCredential:
        """Load a pending TESTNET credential for a read-only verification call."""
        validated = context.validated()
        if validated.platform_admin:
            raise BrokerAccountError("Tenant context is required")
        account_uuid = self._uuid(account_id, "account id")
        async with self.database.tenant_transaction(validated) as conn:
            row = await conn.fetchrow(
                """
                SELECT id, broker, api_key_ciphertext, api_secret_ciphertext,
                       environment, status
                FROM broker_accounts
                WHERE id=$1::uuid AND status IN ('pending','error')
                  AND environment='TESTNET' AND broker='BINANCE_SPOT'
                """,
                account_uuid,
            )
        if row is None:
            raise BrokerAccountError("Pending TESTNET account is unavailable")
        try:
            api_key = self.vault.decrypt(row["api_key_ciphertext"])
            api_secret = self.vault.decrypt(row["api_secret_ciphertext"])
        except SecretVaultError as exc:
            raise BrokerAccountError("Broker credentials could not be loaded") from exc
        return BrokerCredential(
            account_id=str(row["id"]), broker=row["broker"],
            api_key=api_key, api_secret=api_secret,
        )

    async def set_testnet_verified(
        self, *, context: TenantContext, account_id: str, actor_user_id: str,
    ) -> bool:
        validated = context.validated()
        if validated.platform_admin:
            raise BrokerAccountError("Tenant context is required")
        account_uuid = self._uuid(account_id, "account id")
        actor_id = self._uuid(actor_user_id, "actor id")
        async with self.database.tenant_transaction(validated) as conn:
            row = await conn.fetchrow(
                """
                UPDATE broker_accounts
                SET status='verified', updated_at=now()
                WHERE id=$1::uuid AND environment='TESTNET'
                  AND broker='BINANCE_SPOT' AND status IN ('pending','error')
                RETURNING id
                """,
                account_uuid,
            )
            if row is None:
                return False
            await conn.execute(
                """
                INSERT INTO tenant_audit_events
                    (tenant_id, actor_user_id, event_type, resource_type, resource_id, metadata)
                VALUES ($1::uuid, $2::uuid, 'broker.testnet_verified',
                        'broker_account', $3, '{}'::jsonb)
                """,
                validated.tenant_id, actor_id, account_uuid,
            )
        return True

    async def set_testnet_verification_error(
        self, *, context: TenantContext, account_id: str,
    ) -> None:
        validated = context.validated()
        if validated.platform_admin:
            raise BrokerAccountError("Tenant context is required")
        account_uuid = self._uuid(account_id, "account id")
        async with self.database.tenant_transaction(validated) as conn:
            await conn.execute(
                """
                UPDATE broker_accounts SET status='error', updated_at=now()
                WHERE id=$1::uuid AND environment='TESTNET' AND status='pending'
                """,
                account_uuid,
            )

    async def disable(
        self, *, context: TenantContext, account_id: str, actor_user_id: str,
    ) -> bool:
        """Disable a tenant broker account and prevent future worker credential loads."""
        validated = context.validated()
        if validated.platform_admin:
            raise BrokerAccountError("Tenant context is required")
        account_uuid = self._uuid(account_id, "account id")
        actor_id = self._uuid(actor_user_id, "actor id")
        async with self.database.tenant_transaction(validated) as conn:
            row = await conn.fetchrow(
                """
                UPDATE broker_accounts
                SET status='disabled', updated_at=now()
                WHERE id=$1::uuid AND status <> 'disabled'
                RETURNING id
                """,
                account_uuid,
            )
            if row is None:
                return False
            # Disabling credentials must stop dependent bots and revoke leases atomically.
            await conn.execute(
                "UPDATE bot_instances SET state='stopped', updated_at=now() WHERE broker_account_id=$1::uuid",
                account_uuid,
            )
            await conn.execute(
                "DELETE FROM worker_leases WHERE bot_id IN (SELECT id FROM bot_instances WHERE broker_account_id=$1::uuid)",
                account_uuid,
            )
            await conn.execute(
                """
                INSERT INTO tenant_audit_events
                    (tenant_id, actor_user_id, event_type, resource_type, resource_id, metadata)
                VALUES ($1::uuid, $2::uuid, 'broker.account_disabled',
                        'broker_account', $3, '{}'::jsonb)
                """,
                validated.tenant_id, actor_id, account_uuid,
            )
        return True

    async def rotate_testnet_credentials(
        self, *, context: TenantContext, account_id: str, actor_user_id: str,
        api_key: str, api_secret: str,
    ) -> BrokerAccountMetadata:
        """Replace TESTNET credentials; force re-verification before worker use."""
        validated = context.validated()
        if validated.platform_admin:
            raise BrokerAccountError("Tenant context is required")
        account_uuid = self._uuid(account_id, "account id")
        actor_id = self._uuid(actor_user_id, "actor id")
        self._validate_credentials(api_key, api_secret)
        try:
            key_ciphertext = self.vault.encrypt(api_key)
            secret_ciphertext = self.vault.encrypt(api_secret)
            fingerprint = self.vault.fingerprint(api_key)
        except SecretVaultError as exc:
            raise BrokerAccountError("Credentials could not be encrypted") from exc
        async with self.database.tenant_transaction(validated) as conn:
            row = await conn.fetchrow(
                """
                UPDATE broker_accounts
                SET api_key_ciphertext=$2, api_secret_ciphertext=$3,
                    api_key_fingerprint=$4, status='pending', updated_at=now()
                WHERE id=$1::uuid AND broker='BINANCE_SPOT'
                  AND environment='TESTNET' AND status <> 'disabled'
                RETURNING id, tenant_id, broker, label, environment, status,
                          api_key_fingerprint
                """,
                account_uuid, key_ciphertext, secret_ciphertext, fingerprint,
            )
            if row is None:
                raise BrokerAccountError("TESTNET account is unavailable")
            # Rotation stops bots and invalidates leases until the new key is verified.
            await conn.execute(
                "UPDATE bot_instances SET state='stopped', updated_at=now() WHERE broker_account_id=$1::uuid",
                account_uuid,
            )
            await conn.execute(
                "DELETE FROM worker_leases WHERE bot_id IN (SELECT id FROM bot_instances WHERE broker_account_id=$1::uuid)",
                account_uuid,
            )
            await conn.execute(
                """
                INSERT INTO tenant_audit_events
                    (tenant_id, actor_user_id, event_type, resource_type, resource_id, metadata)
                VALUES ($1::uuid, $2::uuid, 'broker.credentials_rotated',
                        'broker_account', $3, '{}'::jsonb)
                """,
                validated.tenant_id, actor_id, account_uuid,
            )
        return self._metadata(row)

    async def get_runtime_credential(
        self, *, context: TenantContext, account_id: str,
    ) -> BrokerCredential:
        """Worker-only secret retrieval; callers must never return/log this object."""
        validated = context.validated()
        if validated.platform_admin:
            raise BrokerAccountError("Tenant context is required")
        account_uuid = self._uuid(account_id, "account id")
        async with self.database.tenant_transaction(validated) as conn:
            row = await conn.fetchrow(
                """
                SELECT id, broker, api_key_ciphertext, api_secret_ciphertext,
                       environment, status
                FROM broker_accounts
                WHERE id=$1::uuid AND status='verified'
                  AND environment='TESTNET'
                """,
                account_uuid,
            )
        if row is None:
            raise BrokerAccountError("Broker account is unavailable")
        try:
            api_key = self.vault.decrypt(row["api_key_ciphertext"])
            api_secret = self.vault.decrypt(row["api_secret_ciphertext"])
        except SecretVaultError as exc:
            raise BrokerAccountError("Broker credentials could not be loaded") from exc
        return BrokerCredential(
            account_id=str(row["id"]), broker=row["broker"],
            api_key=api_key, api_secret=api_secret,
        )

    @staticmethod
    def _metadata(row) -> BrokerAccountMetadata:
        return BrokerAccountMetadata(
            account_id=str(row["id"]), tenant_id=str(row["tenant_id"]),
            broker=row["broker"], label=row["label"],
            environment=row["environment"], status=row["status"],
            api_key_fingerprint=row["api_key_fingerprint"],
        )
