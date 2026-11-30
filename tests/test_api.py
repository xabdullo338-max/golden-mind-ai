from fastapi.testclient import TestClient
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
