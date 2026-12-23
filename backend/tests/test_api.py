import pytest
from fastapi.testclient import TestClient

from app import main


@pytest.fixture
def client():
    # No lifespan: these checks need neither the database nor the camera.
    return TestClient(main.app, base_url="http://127.0.0.1")


def test_other_websites_are_blocked(client):
    r = client.post("/api/camera/start", headers={"origin": "https://evil.example"})
    assert r.status_code == 403
    r = client.get("/api/stream", headers={"sec-fetch-site": "cross-site"})
    assert r.status_code == 403
    assert main.engine.snapshot()["status"] == "stopped"


def test_unknown_host_is_blocked(client):
    assert client.get("/api/health", headers={"host": "evil.example"}).status_code == 400


def test_websocket_rejects_other_origins(client):
    with pytest.raises(Exception):
        with client.websocket_connect("/ws", headers={"origin": "https://evil.example"}):
            pass


def test_control_needs_a_running_camera(client):
    assert client.post("/api/control", json={"enabled": True}).status_code == 409


def test_nothing_runs_while_control_is_off(monkeypatch):
    import time

    calls = []
    monkeypatch.setattr("app.actions.set_volume", calls.append)
    main.engine.set_control(False)
    main.engine.worker.submit("volume", 50)
    time.sleep(0.2)
    assert calls == []
    main.engine.set_control(True)
    main.engine.worker.submit("volume", 50)
    time.sleep(0.2)
    main.engine.set_control(False)
    assert calls == [50]
