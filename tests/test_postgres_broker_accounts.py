import os
import uuid

import pytest
from cryptography.fernet import Fernet

from app.broker_accounts import BrokerAccountStore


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
    created = store.add_account(
        tenant_id=tenant, owner_username=owner, broker="BINANCE",
        api_key="postgres-test-api-key", api_secret="postgres-test-api-secret",
        mode="TESTNET",
    )
    assert len(store.list_accounts(tenant_id=tenant, owner_username=owner)) == 1
    assert created["status"] == "stored"
    assert store.list_accounts(tenant_id=tenant, owner_username=owner)[0]["status"] == "stored"
    assert store.list_accounts(tenant_id=tenant, owner_username=other) == []
    assert store.get_credentials(
        account_ref=created["account_ref"], tenant_id=tenant, owner_username=other
    ) is None
    credentials = store.get_credentials(
        account_ref=created["account_ref"], tenant_id=tenant, owner_username=owner
    )
    assert credentials["api_key"] == "postgres-test-api-key"
    assert store.delete_account(
        account_ref=created["account_ref"], tenant_id=tenant, owner_username=owner
    )
    assert store.get_credentials(
        account_ref=created["account_ref"], tenant_id=tenant, owner_username=owner
    ) is None
