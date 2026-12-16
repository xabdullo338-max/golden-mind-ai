import pytest
from uuid import uuid4
from cryptography.fernet import Fernet

from app.secret_vault import SecretVault
from app.tenant_broker_accounts import (
    BrokerAccountError, TenantBrokerAccountService,
)
from app.tenant_db import TenantContext


TENANT = "b0b1c2d3-e4f5-4678-9012-123456789abc"
ACTOR = "a0b1c2d3-e4f5-4678-9012-123456789abc"
KEY = "A" * 32
SECRET = "B" * 48


class FakeConnection:
    def __init__(self):
        self.row = None
        self.fetch_calls = 0

    async def fetchrow(self, query, *args):
        self.fetch_calls += 1
        if query.lstrip().startswith("INSERT") and "'PAPER'" in query:
            self.row = {
                "id": uuid4(), "tenant_id": TENANT, "broker": "BINANCE_SPOT",
                "label": args[1], "environment": "PAPER",
                "status": "verified", "api_key_fingerprint": None,
                "api_key_ciphertext": None, "api_secret_ciphertext": None,
            }
            return self.row
        if query.lstrip().startswith("INSERT"):
            self.row = {
                "id": uuid4(), "tenant_id": TENANT, "broker": "BINANCE_SPOT",
                "label": args[1], "environment": args[2],
                "status": "pending", "api_key_fingerprint": args[5],
                "api_key_ciphertext": args[3], "api_secret_ciphertext": args[4],
            }
            return self.row
        if query.lstrip().startswith("SELECT"):
            if self.row is None:
                return None
            if "environment='TESTNET'" in query and self.row["environment"] != "TESTNET":
                return None
            if "status='verified'" in query and self.row["status"] != "verified":
                return None
            if "status IN ('pending','error')" in query and self.row["status"] not in {"pending", "error"}:
                return None
        if query.lstrip().startswith("UPDATE") and self.row is not None:
            if "SET status='verified'" in query and self.row["status"] in {"pending", "error"}:
                self.row["status"] = "verified"
                return {"id": self.row["id"]}
            if "SET status='error'" in query and self.row["status"] == "pending":
                self.row["status"] = "error"
            if "SET status='disabled'" in query:
                if self.row["status"] == "disabled":
                    return None
                self.row["status"] = "disabled"
                return {"id": self.row["id"]}
            if "api_key_ciphertext=$2" in query and self.row["status"] != "disabled":
                self.row["api_key_ciphertext"] = args[1]
                self.row["api_secret_ciphertext"] = args[2]
                self.row["api_key_fingerprint"] = args[3]
                self.row["status"] = "pending"
                return {
                    "id": self.row["id"], "tenant_id": TENANT,
                    "broker": "BINANCE_SPOT", "label": self.row["label"],
                    "environment": "TESTNET", "status": "pending",
                    "api_key_fingerprint": args[3],
                }
        return self.row

    async def execute(self, query, *args):
        return "INSERT 0 1"

    async def fetch(self, query, *args):
        return [self.row] if self.row else []


class FakeDatabase:
    def __init__(self):
        self.connection = FakeConnection()
        self.contexts = []

    from contextlib import asynccontextmanager
    @asynccontextmanager
    async def tenant_transaction(self, context):
        self.contexts.append(context.validated())
        yield self.connection


@pytest.fixture
def service(monkeypatch):
    monkeypatch.setenv("GMAI_SECRET_KEY", Fernet.generate_key().decode())
    db = FakeDatabase()
    return TenantBrokerAccountService(db, SecretVault()), db


@pytest.mark.asyncio
async def test_create_stores_ciphertext_and_returns_metadata_only(service):
    api, db = service
    result = await api.create(
        context=TenantContext(TENANT), actor_user_id=ACTOR,
        label="Testnet main", environment="TESTNET",
        api_key=KEY, api_secret=SECRET,
    )
    assert result.environment == "TESTNET"
    assert not hasattr(result, "api_key")
    assert db.connection.row["api_key_ciphertext"] != KEY
    assert db.connection.row["api_secret_ciphertext"] != SECRET
    assert db.contexts[0].tenant_id == TENANT


@pytest.mark.asyncio
async def test_runtime_credential_only_available_for_verified_account(service):
    api, db = service
    await api.create(
        context=TenantContext(TENANT), actor_user_id=ACTOR,
        label="Testnet main", environment="TESTNET",
        api_key=KEY, api_secret=SECRET,
    )
    with pytest.raises(BrokerAccountError, match="unavailable"):
        await api.get_runtime_credential(
            context=TenantContext(TENANT),
            account_id=str(db.connection.row["id"]),
        )


@pytest.mark.asyncio
@pytest.mark.parametrize("environment", ["LIVE", "FUTURES", "MARGIN"])
async def test_live_and_non_spot_environments_rejected(service, environment):
    api, _ = service
    with pytest.raises(BrokerAccountError):
        await api.create(
            context=TenantContext(TENANT), actor_user_id=ACTOR,
            label="Not allowed", environment=environment,
            api_key=KEY, api_secret=SECRET,
        )


@pytest.mark.asyncio
async def test_platform_context_cannot_create_broker_account(service):
    api, _ = service
    with pytest.raises(BrokerAccountError, match="tenant context"):
        await api.create(
            context=TenantContext(None, platform_admin=True),
            actor_user_id=ACTOR, label="x", environment="TESTNET",
            api_key=KEY, api_secret=SECRET,
        )


@pytest.mark.asyncio
async def test_invalid_api_key_format_rejected_before_database_write(service):
    api, db = service
    with pytest.raises(BrokerAccountError, match="API key"):
        await api.create(
            context=TenantContext(TENANT), actor_user_id=ACTOR,
            label="Bad", environment="TESTNET",
            api_key="contains spaces", api_secret=SECRET,
        )
    assert db.connection.fetch_calls == 0


@pytest.mark.asyncio
async def test_pending_testnet_credential_can_be_loaded_for_verification_only(service):
    api, db = service
    created = await api.create(
        context=TenantContext(TENANT), actor_user_id=ACTOR,
        label="Testnet verify", environment="TESTNET",
        api_key=KEY, api_secret=SECRET,
    )
    credential = await api.get_pending_testnet_credential(
        context=TenantContext(TENANT), account_id=created.account_id,
    )
    assert credential.api_key == KEY
    assert credential.api_secret == SECRET
    assert db.connection.row["status"] == "pending"


@pytest.mark.asyncio
async def test_testnet_account_marked_verified_only_after_external_check(service):
    api, db = service
    created = await api.create(
        context=TenantContext(TENANT), actor_user_id=ACTOR,
        label="Testnet verify", environment="TESTNET",
        api_key=KEY, api_secret=SECRET,
    )
    updated = await api.set_testnet_verified(
        context=TenantContext(TENANT), account_id=created.account_id,
        actor_user_id=ACTOR,
    )
    assert updated is True
    assert db.connection.row["status"] == "verified"


@pytest.mark.asyncio
async def test_verified_account_cannot_be_loaded_as_pending(service):
    api, db = service
    created = await api.create(
        context=TenantContext(TENANT), actor_user_id=ACTOR,
        label="Testnet verify", environment="TESTNET",
        api_key=KEY, api_secret=SECRET,
    )
    await api.set_testnet_verified(
        context=TenantContext(TENANT), account_id=created.account_id,
        actor_user_id=ACTOR,
    )
    with pytest.raises(BrokerAccountError, match="unavailable"):
        await api.get_pending_testnet_credential(
            context=TenantContext(TENANT), account_id=created.account_id,
        )


@pytest.mark.asyncio
async def test_credential_rotation_forces_reverification_and_replaces_ciphertext(service):
    api, db = service
    created = await api.create(
        context=TenantContext(TENANT), actor_user_id=ACTOR,
        label="Rotate me", environment="TESTNET",
        api_key=KEY, api_secret=SECRET,
    )
    await api.set_testnet_verified(
        context=TenantContext(TENANT), account_id=created.account_id,
        actor_user_id=ACTOR,
    )
    rotated_key = "C" * 40
    rotated_secret = "D" * 48
    result = await api.rotate_testnet_credentials(
        context=TenantContext(TENANT), account_id=created.account_id,
        actor_user_id=ACTOR, api_key=rotated_key, api_secret=rotated_secret,
    )
    assert result.status == "pending"
    assert db.connection.row["api_key_ciphertext"] != rotated_key
    assert db.connection.row["api_secret_ciphertext"] != rotated_secret
    with pytest.raises(BrokerAccountError, match="unavailable"):
        await api.get_runtime_credential(
            context=TenantContext(TENANT), account_id=created.account_id,
        )
    pending = await api.get_pending_testnet_credential(
        context=TenantContext(TENANT), account_id=created.account_id,
    )
    assert pending.api_key == rotated_key
    assert pending.api_secret == rotated_secret


@pytest.mark.asyncio
async def test_disable_prevents_future_runtime_credential_access(service):
    api, db = service
    created = await api.create(
        context=TenantContext(TENANT), actor_user_id=ACTOR,
        label="Disable me", environment="TESTNET",
        api_key=KEY, api_secret=SECRET,
    )
    await api.set_testnet_verified(
        context=TenantContext(TENANT), account_id=created.account_id,
        actor_user_id=ACTOR,
    )
    assert await api.disable(
        context=TenantContext(TENANT), account_id=created.account_id,
        actor_user_id=ACTOR,
    )
    assert db.connection.row["status"] == "disabled"
    with pytest.raises(BrokerAccountError, match="unavailable"):
        await api.get_runtime_credential(
            context=TenantContext(TENANT), account_id=created.account_id,
        )
    assert not await api.disable(
        context=TenantContext(TENANT), account_id=created.account_id,
        actor_user_id=ACTOR,
    )

@pytest.mark.asyncio
async def test_paper_account_is_created_without_exchange_credentials(service):
    api, db = service
    result = await api.create_paper_account(
        context=TenantContext(TENANT), actor_user_id=ACTOR,
        label="Paper simulator",
    )
    assert result.environment == "PAPER"
    assert result.status == "verified"
    assert result.api_key_fingerprint is None
    assert db.connection.row["api_key_ciphertext"] is None
    assert db.connection.row["api_secret_ciphertext"] is None


@pytest.mark.asyncio
async def test_paper_account_never_returns_exchange_runtime_credentials(service):
    api, db = service
    created = await api.create_paper_account(
        context=TenantContext(TENANT), actor_user_id=ACTOR,
        label="Paper simulator",
    )
    with pytest.raises(BrokerAccountError, match="unavailable"):
        await api.get_runtime_credential(
            context=TenantContext(TENANT), account_id=created.account_id,
        )
