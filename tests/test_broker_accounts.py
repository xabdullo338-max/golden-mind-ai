import pytest
from cryptography.fernet import Fernet

from app.broker_accounts import BrokerAccountStore


@pytest.fixture
def store(tmp_path, monkeypatch):
    monkeypatch.setenv("GMAI_SECRET_KEY", Fernet.generate_key().decode())
    return BrokerAccountStore(path=str(tmp_path / "broker-accounts.db"))


def test_credentials_are_encrypted_and_scoped_to_owner_and_tenant(store):
    created = store.add_account(
        tenant_id="tenant-a", owner_username="alice", broker="BINANCE",
        api_key="alice-api-key", api_secret="alice-api-secret", mode="TESTNET",
    )
    listed = store.list_accounts(tenant_id="tenant-a", owner_username="alice")
    assert len(listed) == 1
    assert listed[0]["account_ref"] == created["account_ref"]
    assert "api_key" not in listed[0]
    assert store.list_accounts(tenant_id="tenant-b", owner_username="alice") == []
    assert store.list_accounts(tenant_id="tenant-a", owner_username="bob") == []
    assert store.get_credentials(
        account_ref=created["account_ref"], tenant_id="tenant-b", owner_username="alice"
    ) is None
    assert store.get_credentials(
        account_ref=created["account_ref"], tenant_id="tenant-a", owner_username="bob"
    ) is None
    credentials = store.get_credentials(
        account_ref=created["account_ref"], tenant_id="tenant-a", owner_username="alice"
    )
    assert credentials["api_key"] == "alice-api-key"
    assert credentials["api_secret"] == "alice-api-secret"


def test_live_mode_is_rejected_even_if_requested(store):
    with pytest.raises(ValueError, match="PAPER, TESTNET, or DEMO"):
        store.add_account(
            tenant_id="tenant-a", owner_username="alice", broker="BINANCE",
            api_key="key", api_secret="secret", mode="LIVE",
        )


def test_revoked_account_cannot_be_loaded_or_revoked_twice(store):
    created = store.add_account(
        tenant_id="tenant-a", owner_username="alice", broker="IBKR",
        api_key="key", api_secret=None, mode="PAPER",
    )
    assert store.delete_account(
        account_ref=created["account_ref"], tenant_id="tenant-a", owner_username="alice"
    )
    assert store.get_credentials(
        account_ref=created["account_ref"], tenant_id="tenant-a", owner_username="alice"
    ) is None
    assert not store.delete_account(
        account_ref=created["account_ref"], tenant_id="tenant-a", owner_username="alice"
    )


def test_missing_encryption_key_fails_closed(tmp_path, monkeypatch):
    monkeypatch.delenv("GMAI_SECRET_KEY", raising=False)
    store = BrokerAccountStore(path=str(tmp_path / "broker-accounts.db"))
    with pytest.raises(RuntimeError, match="GMAI_SECRET_KEY"):
        store.add_account(
            tenant_id="tenant-a", owner_username="alice", broker="BINANCE",
            api_key="key", api_secret="secret", mode="TESTNET",
        )
