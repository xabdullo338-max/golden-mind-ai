import pytest
from fastapi.testclient import TestClient

from app.api import app
from app.auth import create_access_token


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv(
        "GMAI_JWT_SECRET",
        "test-secret-for-golden-mind-ai-auth-tests-32bytes",
    )
    return TestClient(app)


def bearer(scopes: list[str]) -> dict[str, str]:
    token = create_access_token("test-user", scopes)
    return {"Authorization": f"Bearer {token}"}


def test_trader_cannot_read_global_account_inventory(client):
    response = client.get("/accounts", headers=bearer(["read", "trade"]))
    assert response.status_code == 403


def test_viewer_cannot_read_global_portfolio(client):
    response = client.get("/portfolio", headers=bearer(["read"]))
    assert response.status_code == 403


def test_trader_cannot_submit_orders(client):
    response = client.post(
        "/orders/test",
        headers=bearer(["read", "trade"]),
        json={
            "client_order_id": "security-test-001",
            "symbol": "BTCUSDT",
            "side": "BUY",
            "quantity": 0.001,
            "order_type": "MARKET",
        },
    )
    assert response.status_code == 403


def test_tenant_admin_cannot_access_global_trading_resources(client):
    headers = bearer(["read", "tenant_admin"])
    for path in ("/accounts", "/portfolio", "/orders/history", "/risk/snapshot"):
        response = client.get(path, headers=headers)
        assert response.status_code == 403, path

    response = client.post("/bot/start", headers=headers, json={})
    assert response.status_code == 403


def test_admin_cannot_override_configured_account_id(client):
    response = client.post(
        "/orders/test",
        headers=bearer(["read", "trade", "admin"]),
        json={
            "client_order_id": "security-test-002",
            "symbol": "BTCUSDT",
            "side": "BUY",
            "quantity": 0.001,
            "order_type": "MARKET",
            "metadata": {"account_id": "SOME-OTHER-ACCOUNT"},
        },
    )
    assert response.status_code == 403
    assert response.json()["detail"] == "Account is not available to this API session"
