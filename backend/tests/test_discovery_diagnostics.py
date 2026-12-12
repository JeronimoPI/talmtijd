# Talmtijd iteration 2: discovery, device role, diagnostics + logs
import os

import pytest
import requests

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL").rstrip("/")
API = f"{BASE_URL}/api"
PIN = "1234"


@pytest.fixture(scope="module")
def token():
    r = requests.post(f"{API}/auth/login", json={"pin": PIN})
    if r.status_code != 200:
        pytest.skip("login failed")
    return r.json()["token"]


@pytest.fixture(scope="module")
def s(token):
    se = requests.Session()
    se.headers.update({"Authorization": f"Bearer {token}"})
    return se


# --- discovery ---
def test_discovery_masters_public():
    r = requests.get(f"{API}/discovery/masters")
    assert r.status_code == 200
    d = r.json()
    me = [m for m in d["masters"] if m.get("self")]
    assert len(me) == 1
    info = requests.get(f"{API}/info").json()
    assert me[0]["master_id"] == info["master_id"]
    assert me[0]["url"].startswith("https://")
    assert me[0]["duplicate_id"] is False
    assert d["this_device_role"] == "master"


# --- device role ---
def test_device_role_remote_forbidden():
    r = requests.post(f"{API}/device/role", json={"role": "client"})
    assert r.status_code == 403
    assert requests.get(f"{API}/info").json()["device_role"] == "master"


def test_device_role_invalid_value(s):
    r = s.post(f"{API}/device/role", json={"role": "bogus"})
    assert r.status_code == 422


def test_device_role_with_auth_and_restore(s):
    try:
        r = s.post(f"{API}/device/role", json={"role": "client"})
        assert r.status_code == 200 and r.json()["device_role"] == "client"
        assert requests.get(f"{API}/info").json()["device_role"] == "client"
        d = requests.get(f"{API}/discovery/masters").json()
        assert not any(m.get("self") for m in d["masters"])
        assert d["this_device_role"] == "client"
    finally:
        r = s.post(f"{API}/device/role", json={"role": "master"})
        assert r.status_code == 200
    assert requests.get(f"{API}/info").json()["device_role"] == "master"


# --- diagnostics ---
def test_diagnostics_requires_auth():
    assert requests.get(f"{API}/diagnostics").status_code == 401
    assert requests.get(f"{API}/diagnostics/logs").status_code == 401
    assert requests.get(f"{API}/diagnostics/logs/download").status_code == 401


def test_diagnostics_structure(s):
    r = s.get(f"{API}/diagnostics")
    assert r.status_code == 200
    d = r.json()
    for k in ("system", "database", "network", "connections", "streamdeck", "timer", "displays", "commands"):
        assert k in d, k
    assert d["database"]["ok"] is True and d["database"]["backend"] == "mongodb"
    assert isinstance(d["system"]["process_uptime_s"], int)
    assert "items" in d["displays"]
    for it in d["displays"]["items"]:
        assert isinstance(it["issues"], list)
        if not it["online"]:
            assert "offline" in it["issues"]


def test_command_sources(s):
    st = s.get(f"{API}/settings").json()
    key = st.get("api_key")
    assert s.post(f"{API}/timer/command", json={"command": "reset"}).status_code == 200
    cmds = s.get(f"{API}/diagnostics").json()["commands"]
    assert cmds[0]["command"] == "reset" and cmds[0]["source"].startswith("console")
    if key:
        r = requests.post(f"{API}/timer/command", json={"command": "reset"}, headers={"X-API-Key": key})
        assert r.status_code == 200
        cmds = s.get(f"{API}/diagnostics").json()["commands"]
        assert cmds[0]["source"] == "api"
    else:
        pytest.fail("api_key not exposed in settings")


def test_logs_filter(s):
    r = s.get(f"{API}/diagnostics/logs", params={"level": "WARNING"})
    assert r.status_code == 200
    assert all(l["level"] in ("WARNING", "ERROR", "CRITICAL") for l in r.json()["logs"])
    r = s.get(f"{API}/diagnostics/logs", params={"q": "command"})
    logs = r.json()["logs"]
    assert len(logs) > 0
    assert all("command" in l["message"].lower() for l in logs)
    r = s.get(f"{API}/diagnostics/logs", params={"q": "zzz_no_match_zzz"})
    assert r.json()["logs"] == []


def test_logs_download(s):
    r = s.get(f"{API}/diagnostics/logs/download")
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("text/plain")
    assert "command" in r.text
