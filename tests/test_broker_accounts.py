import sqlite3

import pytest
from cryptography.fernet import Fernet

from app.broker_accounts import BrokerAccountStore


@pytest.fixture
def store(tmp_path, monkeypatch):
    monkeypatch.setenv("GMAI_SECRET_KEY", Fernet.generate_key().decode())
    return BrokerAccountStore(path=str(tmp_path / "broker-accounts.db"))


def _active_identity(tmp_path, tenant_id="tenant-a", username="alice"):
    from app.users import UserStore
    identities = UserStore(str(tmp_path / (username + "-identity.db")))
    identities.create_tenant(tenant_id, "Test tenant", actor="test")
    identities.create_user(username, "long-test-password-123", "trader", tenant_id=tenant_id)
    return identities


def test_credentials_are_encrypted_and_scoped_to_owner_and_tenant(store, tmp_path):
    identities = _active_identity(tmp_path)
    created = store.add_account(
        tenant_id="tenant-a", owner_username="alice", broker="BINANCE",
        api_key="alice-api-key", api_secret="alice-api-secret", mode="TESTNET",
    )
    listed = store.list_accounts(tenant_id="tenant-a", owner_username="alice")
    assert len(listed) == 1
    assert listed[0]["account_ref"] == created["account_ref"]
    assert created["status"] == "stored"
    assert listed[0]["status"] == "stored"
    assert "api_key" not in listed[0]
    assert store.list_accounts(tenant_id="tenant-b", owner_username="alice") == []
    assert store.list_accounts(tenant_id="tenant-a", owner_username="bob") == []
    assert store.get_credentials(
        account_ref=created["account_ref"], tenant_id="tenant-b", owner_username="alice",
        identity_store=identities,
    ) is None
    assert store.get_credentials(
        account_ref=created["account_ref"], tenant_id="tenant-a", owner_username="bob",
        identity_store=identities,
    ) is None
    credentials = store.get_credentials(
        account_ref=created["account_ref"], tenant_id="tenant-a", owner_username="alice",
        identity_store=identities,
    )
    assert credentials["api_key"] == "alice-api-key"
    assert credentials["api_secret"] == "alice-api-secret"



def test_legacy_connected_state_is_migrated_to_stored(tmp_path, monkeypatch):
    identities = _active_identity(tmp_path)
    key = Fernet.generate_key()
    monkeypatch.setenv("GMAI_SECRET_KEY", key.decode())
    path = tmp_path / "legacy-broker-accounts.db"
    cipher = Fernet(key)
    with sqlite3.connect(path) as db:
        db.execute("""CREATE TABLE broker_accounts (
            account_ref TEXT PRIMARY KEY,
            tenant_id TEXT NOT NULL,
            owner_username TEXT NOT NULL,
            broker TEXT NOT NULL,
            mode TEXT NOT NULL,
            api_key_ciphertext TEXT NOT NULL,
            api_secret_ciphertext TEXT,
            created_at TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'connected'
        )""")
        db.execute(
            """INSERT INTO broker_accounts
            (account_ref,tenant_id,owner_username,broker,mode,api_key_ciphertext,
             api_secret_ciphertext,created_at,status)
            VALUES(?,?,?,?,?,?,?,?, 'connected')""",
            ("legacy-ref", "tenant-a", "alice", "IBKR", "PAPER",
             cipher.encrypt(b"legacy-key").decode(), None, "2026-01-01T00:00:00+00:00"),
        )

    migrated = BrokerAccountStore(path=str(path))
    listed = migrated.list_accounts(tenant_id="tenant-a", owner_username="alice")
    assert listed[0]["status"] == "stored"
    credentials = migrated.get_credentials(
        account_ref="legacy-ref", tenant_id="tenant-a", owner_username="alice",
        identity_store=identities,
    )
    assert credentials["api_key"] == "legacy-key"


def test_binance_requires_api_secret(store):
    with pytest.raises(ValueError, match="BINANCE accounts require both API key and API secret"):
        store.add_account(
            tenant_id="tenant-a", owner_username="alice", broker="BINANCE",
            api_key="key", api_secret=None, mode="TESTNET",
        )


def test_live_mode_is_rejected_even_if_requested(store):
    with pytest.raises(ValueError, match="PAPER, TESTNET, or DEMO"):
        store.add_account(
            tenant_id="tenant-a", owner_username="alice", broker="BINANCE",
            api_key="key", api_secret="secret", mode="LIVE",
        )


def test_revoked_account_cannot_be_loaded_or_revoked_twice(store, tmp_path):
    identities = _active_identity(tmp_path)
    created = store.add_account(
        tenant_id="tenant-a", owner_username="alice", broker="IBKR",
        api_key="key", api_secret=None, mode="PAPER",
    )
    assert store.delete_account(
        account_ref=created["account_ref"], tenant_id="tenant-a", owner_username="alice"
    )
    assert store.get_credentials(
        account_ref=created["account_ref"], tenant_id="tenant-a", owner_username="alice",
        identity_store=identities,
    ) is None
    assert not store.delete_account(
        account_ref=created["account_ref"], tenant_id="tenant-a", owner_username="alice"
    )

    events = store.list_audit(tenant_id="tenant-a", owner_username="alice")
    assert {event["action"] for event in events} == {
        "account.revoked_locally", "account.stored"
    }
    assert all(event["account_ref"] == created["account_ref"] for event in events)
    assert all("api_key" not in event and "api_secret" not in event for event in events)
    assert store.list_audit(tenant_id="tenant-b", owner_username="alice") == []
    assert len(store.list_audit(tenant_id="tenant-a", owner_username="alice", limit=1)) == 1



def test_disabled_user_or_tenant_cannot_load_credentials(store, tmp_path):
    identities = _active_identity(tmp_path)
    created = store.add_account(
        tenant_id="tenant-a", owner_username="alice", broker="BINANCE",
        api_key="secret-key", api_secret="secret-value", mode="TESTNET",
    )
    assert identities.disable_user("alice", actor="test")
    assert store.get_credentials(
        account_ref=created["account_ref"], tenant_id="tenant-a", owner_username="alice",
        identity_store=identities,
    ) is None

    identities2 = _active_identity(tmp_path, tenant_id="tenant-b", username="bob")
    created2 = store.add_account(
        tenant_id="tenant-b", owner_username="bob", broker="BINANCE",
        api_key="secret-key-2", api_secret="secret-value-2", mode="TESTNET",
    )
    assert identities2.disable_tenant("tenant-b", actor="test")
    assert store.get_credentials(
        account_ref=created2["account_ref"], tenant_id="tenant-b", owner_username="bob",
        identity_store=identities2,
    ) is None



def test_missing_encryption_key_fails_closed(tmp_path, monkeypatch):
    monkeypatch.delenv("GMAI_SECRET_KEY", raising=False)
    store = BrokerAccountStore(path=str(tmp_path / "broker-accounts.db"))
    with pytest.raises(RuntimeError, match="GMAI_SECRET_KEY"):
        store.add_account(
            tenant_id="tenant-a", owner_username="alice", broker="BINANCE",
            api_key="key", api_secret="secret", mode="TESTNET",
        )



def _tenant_token(username, role, tenant_id="tenant-a", token_version=0):
    from app.auth import create_access_token, role_scopes
    return create_access_token(
        username, role_scopes(role), role=role, tenant_id=tenant_id,
        token_version=token_version,
    )


def test_api_only_exposes_metadata_and_owner_can_revoke(monkeypatch, tmp_path):
    from fastapi.testclient import TestClient
    import app.api as api
    import app.auth as auth
    from app.users import UserStore

    monkeypatch.setenv("GMAI_JWT_SECRET", "test-secret-for-golden-mind-ai-auth-tests-32bytes")
    monkeypatch.setenv("GMAI_SECRET_KEY", Fernet.generate_key().decode())
    identities = UserStore(str(tmp_path / "identities.db"))
    identities.create_tenant("tenant-a", "Tenant A", actor="root")
    identities.create_user("alice", "alice-long-password-123", "trader", tenant_id="tenant-a")
    identities.create_user("bob", "bob-long-password-123", "trader", tenant_id="tenant-a")
    monkeypatch.setattr(auth, "get_user_store", lambda: identities)
    account_store = BrokerAccountStore(path=str(tmp_path / "broker-accounts.db"))
    monkeypatch.setattr(api, "_broker_account_store", lambda: account_store)

    client = TestClient(api.app)
    alice = {"Authorization": f"Bearer {_tenant_token('alice', 'trader')}"}
    bob = {"Authorization": f"Bearer {_tenant_token('bob', 'trader')}"}

    created = client.post(
        "/my/broker-accounts", headers=alice,
        json={"broker": "BINANCE", "api_key": "alice-key", "api_secret": "alice-secret", "mode": "TESTNET"},
    )
    assert created.status_code == 201
    assert created.json()["status"] == "stored"
    account_ref = created.json()["account_ref"]
    assert "api_key" not in created.text
    assert "api_secret" not in created.text

    assert client.get("/my/broker-accounts", headers=alice).json()["accounts"][0]["account_ref"] == account_ref
    assert client.get("/my/broker-accounts", headers=bob).json()["accounts"] == []
    audit = client.get("/my/broker-accounts/audit", headers=alice)
    assert audit.status_code == 200
    assert [event["action"] for event in audit.json()["events"]] == ["account.stored"]
    assert client.get("/my/broker-accounts/audit", headers=bob).json()["events"] == []
    assert client.delete(f"/my/broker-accounts/{account_ref}", headers=bob).status_code == 404
    revoked = client.delete(f"/my/broker-accounts/{account_ref}", headers=alice)
    assert revoked.status_code == 200
    assert revoked.json()["status"] == "revoked_locally"
    audit_after_revoke = client.get("/my/broker-accounts/audit", headers=alice).json()["events"]
    assert {event["action"] for event in audit_after_revoke} == {
        "account.revoked_locally", "account.stored"
    }
    assert all("api_key" not in event and "api_secret" not in event for event in audit_after_revoke)


def test_api_rejects_binance_account_without_secret(monkeypatch, tmp_path):
    from fastapi.testclient import TestClient
    import app.api as api
    import app.auth as auth
    from app.users import UserStore

    monkeypatch.setenv("GMAI_JWT_SECRET", "test-secret-for-golden-mind-ai-auth-tests-32bytes")
    identities = UserStore(str(tmp_path / "identities.db"))
    identities.create_tenant("tenant-a", "Tenant A", actor="root")
    identities.create_user("trader-a", "trader-long-password-123", "trader", tenant_id="tenant-a")
    monkeypatch.setattr(auth, "get_user_store", lambda: identities)
    account_store = BrokerAccountStore(path=str(tmp_path / "broker-accounts.db"))
    monkeypatch.setattr(api, "_broker_account_store", lambda: account_store)

    client = TestClient(api.app)
    trader = {"Authorization": f"Bearer {_tenant_token('trader-a', 'trader')}"}
    response = client.post(
        "/my/broker-accounts", headers=trader,
        json={"broker": "BINANCE", "api_key": "key", "mode": "TESTNET"},
    )
    assert response.status_code == 422
    assert "BINANCE accounts require both API key and API secret" in response.json()["detail"]
    assert account_store.list_accounts(tenant_id="tenant-a", owner_username="trader-a") == []


def test_api_rejects_live_mode_and_viewer_cannot_add_account(monkeypatch, tmp_path):
    from fastapi.testclient import TestClient
    import app.api as api
    import app.auth as auth
    from app.users import UserStore

    monkeypatch.setenv("GMAI_JWT_SECRET", "test-secret-for-golden-mind-ai-auth-tests-32bytes")
    identities = UserStore(str(tmp_path / "identities.db"))
    identities.create_tenant("tenant-a", "Tenant A", actor="root")
    identities.create_user("viewer-a", "viewer-long-password-123", "viewer", tenant_id="tenant-a")
    identities.create_user("trader-a", "trader-long-password-123", "trader", tenant_id="tenant-a")
    monkeypatch.setattr(auth, "get_user_store", lambda: identities)
    account_store = BrokerAccountStore(path=str(tmp_path / "broker-accounts.db"))
    monkeypatch.setattr(api, "_broker_account_store", lambda: account_store)

    client = TestClient(api.app)
    viewer = {"Authorization": f"Bearer {_tenant_token('viewer-a', 'viewer')}"}
    denied = client.post(
        "/my/broker-accounts", headers=viewer,
        json={"broker": "BINANCE", "api_key": "key", "api_secret": "secret", "mode": "PAPER"},
    )
    assert denied.status_code == 403

    trader = {"Authorization": f"Bearer {_tenant_token('trader-a', 'trader')}"}
    live = client.post(
        "/my/broker-accounts", headers=trader,
        json={"broker": "BINANCE", "api_key": "key", "api_secret": "secret", "mode": "LIVE"},
    )
    assert live.status_code == 422


def test_risk_profiles_are_persisted_and_scoped_to_active_account(store):
    from app.tenant_runtime import TenantRiskConfig

    created = store.add_account(
        tenant_id="tenant-a", owner_username="alice", broker="BINANCE",
        api_key="risk-key", api_secret="risk-secret", mode="TESTNET",
    )
    initial = store.get_risk_profile(
        account_ref=created["account_ref"], tenant_id="tenant-a", owner_username="alice"
    )
    assert initial["max_total_exposure_pct"] == 50.0
    profile = TenantRiskConfig(
        risk_per_trade_pct=0.1, max_position_pct=10,
        daily_loss_limit_pct=0.5, max_total_exposure_pct=20,
        max_open_positions=1, max_consecutive_losses=2, max_trades_per_hour=20,
    )
    saved = store.save_risk_profile(
        account_ref=created["account_ref"], tenant_id="tenant-a",
        owner_username="alice", config=profile,
    )
    assert saved["max_total_exposure_pct"] == 20
    assert store.get_risk_profile(
        account_ref=created["account_ref"], tenant_id="tenant-a", owner_username="alice"
    ) == saved
    assert store.get_risk_profile(
        account_ref=created["account_ref"], tenant_id="tenant-a", owner_username="mallory"
    ) is None
    assert store.save_risk_profile(
        account_ref=created["account_ref"], tenant_id="tenant-b",
        owner_username="alice", config=profile,
    ) is None
    with pytest.raises(ValueError, match="daily_loss_limit_pct"):
        store.save_risk_profile(
            account_ref=created["account_ref"], tenant_id="tenant-a",
            owner_username="alice", config={"daily_loss_limit_pct": 9},
        )
    assert store.delete_account(
        account_ref=created["account_ref"], tenant_id="tenant-a", owner_username="alice"
    )
    assert store.get_risk_profile(
        account_ref=created["account_ref"], tenant_id="tenant-a", owner_username="alice"
    ) is None
    assert store.save_risk_profile(
        account_ref=created["account_ref"], tenant_id="tenant-a",
        owner_username="alice", config=profile,
    ) is None


def test_api_persists_and_isolates_broker_risk_profiles(monkeypatch, tmp_path):
    from fastapi.testclient import TestClient
    import app.api as api
    import app.auth as auth
    from app.users import UserStore

    monkeypatch.setenv("GMAI_JWT_SECRET", "test-secret-for-golden-mind-ai-auth-tests-32bytes")
    monkeypatch.setenv("GMAI_SECRET_KEY", Fernet.generate_key().decode())
    identities = UserStore(str(tmp_path / "risk-identities.db"))
    identities.create_tenant("tenant-a", "Tenant A", actor="root")
    identities.create_user("alice", "alice-long-password-123", "trader", tenant_id="tenant-a")
    identities.create_user("bob", "bob-long-password-123", "trader", tenant_id="tenant-a")
    monkeypatch.setattr(auth, "get_user_store", lambda: identities)
    account_store = BrokerAccountStore(path=str(tmp_path / "risk-accounts.db"))
    monkeypatch.setattr(api, "_broker_account_store", lambda: account_store)
    monkeypatch.setattr(api, "tenant_runtime_registry", __import__(
        "app.tenant_runtime", fromlist=["TenantRuntimeRegistry"]
    ).TenantRuntimeRegistry())

    client = TestClient(api.app)
    alice = {"Authorization": f"Bearer {_tenant_token('alice', 'trader')}"}
    bob = {"Authorization": f"Bearer {_tenant_token('bob', 'trader')}"}
    created = client.post(
        "/my/broker-accounts", headers=alice,
        json={"broker": "BINANCE", "api_key": "alice-key", "api_secret": "alice-secret", "mode": "TESTNET"},
    )
    assert created.status_code == 201
    ref = created.json()["account_ref"]
    defaults = client.get(f"/my/broker-accounts/{ref}/risk", headers=alice)
    assert defaults.status_code == 200
    assert defaults.json()["risk_profile"]["max_total_exposure_pct"] == 50.0
    update = client.put(
        f"/my/broker-accounts/{ref}/risk", headers=alice,
        json={
            "risk_per_trade_pct": 0.1, "max_position_pct": 10,
            "daily_loss_limit_pct": 0.5, "max_total_exposure_pct": 20,
            "max_open_positions": 1, "max_consecutive_losses": 2,
            "max_trades_per_hour": 20,
        },
    )
    assert update.status_code == 200
    assert update.json()["risk_profile"]["max_total_exposure_pct"] == 20
    assert client.get(f"/my/broker-accounts/{ref}/risk", headers=bob).status_code == 404
    invalid = client.put(
        f"/my/broker-accounts/{ref}/risk", headers=alice,
        json={
            "risk_per_trade_pct": 0.1, "max_position_pct": 10,
            "daily_loss_limit_pct": 2, "max_total_exposure_pct": 20,
            "max_open_positions": 1, "max_consecutive_losses": 2,
            "max_trades_per_hour": 20,
        },
    )
    assert invalid.status_code == 422
