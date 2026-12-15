import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect
from app.api import app

def test_health():
    client = TestClient(app)
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"

def test_kill_switch_requires_admin_auth():
    client = TestClient(app)
    response = client.post("/kill-switch/stop")
    assert response.status_code == 401


def test_bot_status_requires_auth():
    client = TestClient(app)
    response = client.get("/bot/status")
    assert response.status_code == 401


def test_bot_start_requires_admin_auth():
    client = TestClient(app)
    response = client.post("/bot/start")
    assert response.status_code == 401


def test_bot_stop_requires_admin_auth():
    client = TestClient(app)
    response = client.post("/bot/stop")
    assert response.status_code == 401


def test_trader_cannot_read_shared_platform_accounts(monkeypatch):
    monkeypatch.setenv("GMAI_JWT_SECRET", "test-secret-for-golden-mind-ai-auth-tests-32bytes")
    from app.auth import create_access_token
    client = TestClient(app)
    token = create_access_token("trader-1", ["read", "trade"])
    response = client.get("/accounts", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 403


def test_trader_cannot_submit_orders_to_shared_platform_account(monkeypatch):
    monkeypatch.setenv("GMAI_JWT_SECRET", "test-secret-for-golden-mind-ai-auth-tests-32bytes")
    from app.auth import create_access_token
    client = TestClient(app)
    token = create_access_token("trader-1", ["read", "trade"])
    response = client.post(
        "/orders/test",
        json={
            "client_order_id": "tenant-isolation-deny-001",
            "symbol": "BTCUSDT",
            "side": "BUY",
            "quantity": 0.001,
        },
        headers={"Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 403


def test_viewer_cannot_read_shared_portfolio(monkeypatch):
    monkeypatch.setenv("GMAI_JWT_SECRET", "test-secret-for-golden-mind-ai-auth-tests-32bytes")
    from app.auth import create_access_token
    client = TestClient(app)
    token = create_access_token("viewer-1", ["read"])
    response = client.get("/portfolio", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 403

def test_viewer_cannot_subscribe_to_global_event_stream(monkeypatch):
    monkeypatch.setenv("GMAI_JWT_SECRET", "test-secret-for-golden-mind-ai-auth-tests-32bytes")
    from app.auth import create_access_token
    client = TestClient(app)
    token = create_access_token("viewer-2", ["read"])
    with pytest.raises(WebSocketDisconnect):
        with client.websocket_connect(f"/ws/events?token={token}") as websocket:
            websocket.receive_json()

