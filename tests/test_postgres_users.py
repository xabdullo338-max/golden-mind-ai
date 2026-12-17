import os
import uuid

import pytest

from app.postgres_users import PostgresUserStore
from app.users import DuplicateRecordError


@pytest.fixture
def store():
    dsn = os.getenv("DATABASE_URL", "").strip()
    if not dsn:
        pytest.skip("DATABASE_URL is not configured")
    return PostgresUserStore(dsn)


def test_postgres_tenant_user_lifecycle_and_token_version(store):
    tenant_id = "ci-" + uuid.uuid4().hex[:16]
    username = "user-" + uuid.uuid4().hex[:16]

    store.create_tenant(tenant_id, "CI tenant", actor="ci-super-admin")
    store.create_user(
        username,
        "postgres-test-password-123",
        "trader",
        tenant_id=tenant_id,
        actor="ci-super-admin",
    )

    user = store.get_user(username)
    assert user is not None
    assert user["tenant_id"] == tenant_id
    assert user["token_version"] == 0
    assert store.authenticate(username, "postgres-test-password-123") is not None
    assert store.authenticate(username, "wrong-password") is None

    assert store.reset_password(
        username,
        "postgres-test-password-456",
        actor="ci-super-admin",
    )
    reset_user = store.get_user(username)
    assert reset_user["token_version"] == 1
    assert store.authenticate(username, "postgres-test-password-123") is None
    assert store.authenticate(username, "postgres-test-password-456") is not None

    assert store.disable_tenant(tenant_id, actor="ci-super-admin")
    disabled_user = store.get_user(username)
    assert disabled_user["disabled"] is True
    assert disabled_user["token_version"] == 2
    assert store.authenticate(username, "postgres-test-password-456") is None


def test_postgres_rejects_duplicate_tenant(store):
    tenant_id = "dup-" + uuid.uuid4().hex[:16]
    store.create_tenant(tenant_id, "Duplicate test", actor="ci-super-admin")
    with pytest.raises(DuplicateRecordError):
        store.create_tenant(tenant_id, "Duplicate test", actor="ci-super-admin")
