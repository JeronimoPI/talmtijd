# Talmtijd iteration 12: POST /api/local-display/live (remote LIVE for local Master screen)
import os

import pytest
import requests

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL").rstrip("/")
API = f"{BASE_URL}/api"


@pytest.fixture(scope="module")
def s():
    r = requests.post(f"{API}/auth/login", json={"pin": "1234"})
    if r.status_code != 200:
        pytest.skip("login failed")
    se = requests.Session()
    se.headers.update({"Authorization": f"Bearer {r.json()['token']}"})
    return se


def _timer_core(st):
    keys = ("status", "duration_ms", "remaining_ms", "blackout", "seq")
    t = st.get("timer", st) if isinstance(st, dict) else st
    return {k: t.get(k) for k in keys if k in t}


# Auth required
def test_live_requires_auth():
    r = requests.post(f"{API}/local-display/live", json={"mode": "on"})
    assert r.status_code == 401, r.text


# Invalid mode -> 422
def test_live_invalid_mode(s):
    r = s.post(f"{API}/local-display/live", json={"mode": "bogus"})
    assert r.status_code == 422
    r = s.post(f"{API}/local-display/live", json={})
    assert r.status_code == 422


# on/off/toggle ok, timer unchanged, diagnostics records commands
@pytest.mark.parametrize("mode,cmd", [("on", "live_enter"), ("off", "live_exit"), ("toggle", "live_toggle")])
def test_live_modes(s, mode, cmd):
    before = s.get(f"{API}/state").json()
    r = s.post(f"{API}/local-display/live", json={"mode": mode})
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["ok"] is True and d["mode"] == mode
    after = s.get(f"{API}/state").json()
    assert _timer_core(before) == _timer_core(after)
    cmds = s.get(f"{API}/diagnostics").json()["commands"]
    top = cmds[0]
    assert top["command"] == cmd
    assert top["source"].startswith("remote:")
