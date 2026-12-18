import os
import uuid

import pytest
from cryptography.fernet import Fernet

from app.broker_accounts import BrokerAccountStore
from app.postgres_users import PostgresUserStore


@pytest.fixture
def store(monkeypatch):
    dsn = os.getenv("DATABASE_URL", "").strip()
    if not dsn:
        pytest.skip("DATABASE_URL is not configured")
    monkeypatch.setenv("GMAI_SECRET_KEY", Fernet.generate_key().decode())
    return BrokerAccountStore(dsn=dsn)


def test_postgres_broker_credentials_are_owner_scoped_and_revocable(store):
    tenant = "pg-" + uuid.uuid4().hex[:12]
    owner = "owner-" + uuid.uuid4().hex[:12]
    other = "other-" + uuid.uuid4().hex[:12]
    identities = PostgresUserStore(store.dsn)
    identities.create_tenant(tenant, "Postgres broker test", actor="test")
    identities.create_user(owner, "postgres-test-password-123", "trader", tenant_id=tenant)
    created = store.add_account(
        tenant_id=tenant, owner_username=owner, broker="BINANCE",
        api_key="postgres-test-api-key", api_secret="postgres-test-api-secret",
        mode="TESTNET",
    )
    assert len(store.list_accounts(tenant_id=tenant, owner_username=owner)) == 1
    assert created["status"] == "stored"
    assert store.list_accounts(tenant_id=tenant, owner_username=owner)[0]["status"] == "stored"
    stored_events = store.list_audit(tenant_id=tenant, owner_username=owner)
    assert len(stored_events) == 1
    assert stored_events[0]["action"] == "account.stored"
    assert store.list_audit(tenant_id=tenant, owner_username=other) == []
    assert store.list_accounts(tenant_id=tenant, owner_username=other) == []
    assert store.get_credentials(
        account_ref=created["account_ref"], tenant_id=tenant, owner_username=other,
        identity_store=identities,
    ) is None
    credentials = store.get_credentials(
        account_ref=created["account_ref"], tenant_id=tenant, owner_username=owner,
        identity_store=identities,
    )
    assert credentials["api_key"] == "postgres-test-api-key"
    assert store.delete_account(
        account_ref=created["account_ref"], tenant_id=tenant, owner_username=owner
    )
    audit_events = store.list_audit(tenant_id=tenant, owner_username=owner)
    assert {event["action"] for event in audit_events} == {
        "account.stored", "account.revoked_locally"
    }
    assert all("api_key" not in event and "api_secret" not in event for event in audit_events)
    assert store.get_credentials(
        account_ref=created["account_ref"], tenant_id=tenant, owner_username=owner,
        identity_store=identities,
    ) is None


def test_postgres_risk_profiles_are_persisted_and_owner_scoped(store):
    from app.tenant_runtime import TenantRiskConfig

    tenant = "risk-" + uuid.uuid4().hex[:12]
    owner = "owner-" + uuid.uuid4().hex[:12]
    created = store.add_account(
        tenant_id=tenant, owner_username=owner, broker="BINANCE",
        api_key="pg-risk-key", api_secret="pg-risk-secret", mode="TESTNET",
    )
    profile = TenantRiskConfig(
        risk_per_trade_pct=0.1, max_position_pct=10,
        daily_loss_limit_pct=0.5, max_total_exposure_pct=20,
        max_open_positions=1, max_consecutive_losses=2, max_trades_per_hour=20,
    )
    saved = store.save_risk_profile(
        account_ref=created["account_ref"], tenant_id=tenant,
        owner_username=owner, config=profile,
    )
    assert saved["max_total_exposure_pct"] == 20
    assert store.get_risk_profile(
        account_ref=created["account_ref"], tenant_id=tenant, owner_username=owner
    ) == saved
    assert store.get_risk_profile(
        account_ref=created["account_ref"], tenant_id=tenant, owner_username="someone-else"
    ) is None
    assert store.delete_account(
        account_ref=created["account_ref"], tenant_id=tenant, owner_username=owner
    )
    assert store.get_risk_profile(
        account_ref=created["account_ref"], tenant_id=tenant, owner_username=owner
    ) is None
