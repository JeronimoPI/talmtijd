# Desktop launcher (uvicorn http=h11, ws=websockets, loop=asyncio, file storage) on localhost:8790 - REST + WS + registry
import json
import os
import time
import uuid

import pytest
import requests
from websockets.sync.client import connect

BASE = os.environ.get("LAUNCHER_URL", "http://localhost:8790")
WS = BASE.replace("http", "ws", 1)


def _recv_until(ws, pred, timeout=6):
    end = time.time() + timeout
    while time.time() < end:
        try:
            m = json.loads(ws.recv(timeout=max(0.1, end - time.time())))
        except TimeoutError:
            break
        if pred(m):
            return m
    return None


@pytest.fixture(scope="module")
def token():
    r = requests.post(f"{BASE}/api/auth/login", json={"pin": "1234"}, timeout=10)
    assert r.status_code == 200, r.text
    t = r.json().get("token")
    assert isinstance(t, str) and t
    return t


@pytest.fixture(scope="module")
def auth(token):
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture(scope="module")
def created_screens(auth):
    ids = []
    yield ids
    for sid in ids:
        requests.delete(f"{BASE}/api/registry/screens/{sid}", headers=auth, timeout=10)


# health + server header (h11)
def test_health():
    r = requests.get(f"{BASE}/api/health", timeout=10)
    assert r.status_code == 200
    d = r.json()
    assert d["ok"] is True and d["version"] == "1.2.0"


def test_login_wrong_pin():
    r = requests.post(f"{BASE}/api/auth/login", json={"pin": "0000"}, timeout=10)
    assert r.status_code in (401, 403)


# frontend served by the launcher
@pytest.mark.parametrize("path", ["/", "/screen", "/login"])
def test_frontend_served(path):
    r = requests.get(f"{BASE}{path}", timeout=10)
    assert r.status_code == 200
    assert "<div id=\"root\">" in r.text or 'id="root"' in r.text


# timer REST
def test_timer_start_pause_reset(auth):
    r = requests.post(f"{BASE}/api/timer/command", json={"command": "reset"}, headers=auth, timeout=10)
    assert r.status_code == 200, r.text
    r = requests.post(f"{BASE}/api/timer/command", json={"command": "start"}, headers=auth, timeout=10)
    assert r.status_code == 200, r.text
    s = requests.get(f"{BASE}/api/state", timeout=10).json()
    assert s.get("status") == "running", s
    r = requests.post(f"{BASE}/api/timer/command", json={"command": "pause"}, headers=auth, timeout=10)
    assert r.status_code == 200
    s = requests.get(f"{BASE}/api/state", timeout=10).json()
    assert s.get("status") == "paused", s
    requests.post(f"{BASE}/api/timer/command", json={"command": "reset"}, headers=auth, timeout=10)
    s = requests.get(f"{BASE}/api/state", timeout=10).json()
    assert s.get("status") in ("idle", "ready", "stopped"), s


def test_timer_command_requires_auth():
    r = requests.post(f"{BASE}/api/timer/command", json={"command": "start"}, timeout=10)
    assert r.status_code in (401, 403)


# WebSocket (websockets impl) - control socket receives state updates
def test_ws_control_state_after_start(token, auth):
    requests.post(f"{BASE}/api/timer/command", json={"command": "reset"}, headers=auth, timeout=10)
    with connect(f"{WS}/api/ws/control?token={token}", open_timeout=10) as ws:
        first = _recv_until(ws, lambda m: m.get("type") == "state")
        assert first is not None
        ws.send(json.dumps({"type": "ping", "t0": 1}))
        assert _recv_until(ws, lambda m: m.get("type") == "pong") is not None
        requests.post(f"{BASE}/api/timer/command", json={"command": "start"}, headers=auth, timeout=10)
        upd = _recv_until(ws, lambda m: m.get("type") == "state" and m["state"].get("status") == "running")
        assert upd is not None, "no running state pushed over ws"
    requests.post(f"{BASE}/api/timer/command", json={"command": "reset"}, headers=auth, timeout=10)


def test_ws_control_unauthorized():
    with connect(f"{WS}/api/ws/control?token=bad", open_timeout=10) as ws:
        m = _recv_until(ws, lambda m: True)
        assert m and m["type"] == "unauthorized"


def test_ws_display_redirect():
    with connect(f"{WS}/api/ws/display?display_id=x", open_timeout=10) as ws:
        m = _recv_until(ws, lambda m: True)
        assert m and m["type"] == "use_screen"


# Registry: announce from /screen -> approve + assign -> ws/screen gets master state + timer updates
def test_registry_screen_flow(auth, created_screens):
    sid = str(uuid.uuid4())
    r = requests.post(f"{BASE}/api/screens/announce", json={"uuid": sid, "name": "TEST_launcher_screen", "device_type": "desktop", "version": "1.2.0"}, timeout=10)
    assert r.status_code == 200, r.text
    d = r.json()
    created_screens.append(sid)
    assert d.get("token") and d.get("short_code")
    lst = requests.get(f"{BASE}/api/registry/screens", headers=auth, timeout=10).json()
    items = lst if isinstance(lst, list) else lst.get("screens", [])
    me = next(s for s in items if s["id"] == sid)
    assert me["status"] == "pending"
    with connect(f"{WS}/api/ws/screen?id={sid}&token={d['token']}", open_timeout=10) as ws:
        m = _recv_until(ws, lambda m: m.get("type") == "screen")
        assert m and m["status"] == "pending"
        assert requests.post(f"{BASE}/api/registry/screens/{sid}/action", json={"action": "approve"}, headers=auth, timeout=10).status_code == 200
        mid = requests.get(f"{BASE}/api/info", timeout=10).json()["master_id"]
        assert requests.patch(f"{BASE}/api/registry/screens/{sid}", json={"master_id": mid}, headers=auth, timeout=10).status_code == 200
        m = _recv_until(ws, lambda m: m.get("type") == "screen" and m.get("master"))
        assert m, "assigned screen msg not received"
        requests.post(f"{BASE}/api/timer/command", json={"command": "start"}, headers=auth, timeout=10)
        st = _recv_until(ws, lambda m: m.get("type") == "state" and (m.get("state") or {}).get("status") == "running")
        assert st, "screen did not receive running state"
    requests.post(f"{BASE}/api/timer/command", json={"command": "reset"}, headers=auth, timeout=10)


def test_ws_screen_bad_token():
    with connect(f"{WS}/api/ws/screen?id=nonexist-1234&token=x", open_timeout=10) as ws:
        m = _recv_until(ws, lambda m: True)
        assert m and m["type"] == "unauthorized"
