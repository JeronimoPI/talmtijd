# Talmtijd iteration 11: local LIVE mode (profile 'local', settings, live_* commands, remote endpoint) + Stream Deck connection panel APIs
import io
import os
import time
import zipfile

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


def _cmd(s, c, sec=None):
    r = s.post(f"{API}/timer/command", json={"command": c, "seconds": sec})
    assert r.status_code == 200, r.text
    return r.json()


# Built-in local profile
def test_local_profile_exists_and_undeletable(s):
    profs = s.get(f"{API}/profiles").json()
    loc = [p for p in profs if p["id"] == "local"]
    assert loc and loc[0]["name"] == "Lokaal Master-scherm"
    r = s.delete(f"{API}/profiles/local")
    assert r.status_code == 400
    assert any(p["id"] == "local" for p in s.get(f"{API}/profiles").json())


# Settings persistence of LIVE fields
def test_settings_live_fields_persist(s):
    orig = s.get(f"{API}/settings").json()
    keys = ("local_profile_id", "live_touch_exit", "live_autostart", "live_exit_key", "live_hide_cursor")
    try:
        body = {"local_profile_id": "jury", "live_touch_exit": False, "live_autostart": True, "live_exit_key": "F10", "live_hide_cursor": False}
        r = s.put(f"{API}/settings", json=body)
        assert r.status_code == 200
        g = s.get(f"{API}/settings").json()
        for k, v in body.items():
            assert g[k] == v, k
    finally:
        restore = {k: orig.get(k) for k in keys if orig.get(k) is not None}
        restore.setdefault("local_profile_id", "local")
        restore.setdefault("live_touch_exit", True)
        restore.setdefault("live_autostart", False)
        restore.setdefault("live_hide_cursor", True)
        restore.setdefault("live_exit_key", "")
        s.put(f"{API}/settings", json=restore)


def test_settings_exit_key_too_long_rejected(s):
    r = s.put(f"{API}/settings", json={"live_exit_key": "x" * 25})
    assert r.status_code == 422


# live_* commands never alter timer state
@pytest.mark.parametrize("c", ["live_enter", "live_toggle", "live_exit"])
def test_live_command_does_not_change_timer(s, c):
    _cmd(s, "select", 90)
    st = _cmd(s, "start")
    assert st["status"] == "running"
    before = s.get(f"{API}/state").json()
    disp_before = len(s.get(f"{API}/displays").json())
    after = _cmd(s, c)
    assert after["status"] == "running"
    assert after["duration_ms"] == before["duration_ms"]
    time.sleep(1.2)
    st2 = s.get(f"{API}/state").json()
    assert st2["status"] == "running"
    assert len(s.get(f"{API}/displays").json()) == disp_before
    _cmd(s, "reset")


def test_live_command_requires_auth():
    r = requests.post(f"{API}/timer/command", json={"command": "live_toggle"})
    assert r.status_code == 401


# Remote admin endpoint POST /api/local-display/live (requested feature)
def test_local_display_live_noauth_401():
    r = requests.post(f"{API}/local-display/live", json={"mode": "on"})
    assert r.status_code == 401, f"got {r.status_code} {r.text}"


@pytest.mark.parametrize("mode", ["on", "off", "toggle"])
def test_local_display_live_modes(s, mode):
    before = s.get(f"{API}/state").json()
    r = s.post(f"{API}/local-display/live", json={"mode": mode})
    assert r.status_code == 200, f"got {r.status_code} {r.text}"
    assert r.json().get("ok") is True
    after = s.get(f"{API}/state").json()
    assert after["status"] == before["status"]


def test_local_display_live_invalid_mode(s):
    r = s.post(f"{API}/local-display/live", json={"mode": "banana"})
    assert r.status_code in (400, 422), f"got {r.status_code}"


# Stream Deck connection panel APIs
def test_streamdeck_scan_honest(s):
    r = s.post(f"{API}/streamdeck/scan")
    assert r.status_code == 200
    d = r.json()
    assert d["diagnosis"] != "operational"
    assert d.get("devices", []) == []


def test_streamdeck_scan_requires_admin():
    assert requests.post(f"{API}/streamdeck/scan").status_code == 401


def test_elgato_plugin_zip(s):
    r = s.get(f"{API}/streamdeck/elgato-plugin")
    assert r.status_code == 200
    z = zipfile.ZipFile(io.BytesIO(r.content))
    names = z.namelist()
    assert any(n.endswith("manifest.json") for n in names), names


def test_satellite_toggle(s):
    orig = s.get(f"{API}/streamdeck/satellite").json()
    try:
        r = s.put(f"{API}/streamdeck/satellite", json={"enabled": not orig["enabled"], "port": orig["port"]})
        assert r.status_code == 200
        assert r.json()["enabled"] == (not orig["enabled"])
        assert s.get(f"{API}/streamdeck/satellite").json()["enabled"] == (not orig["enabled"])
    finally:
        s.put(f"{API}/streamdeck/satellite", json={"enabled": orig["enabled"], "port": orig["port"]})


def test_satellite_bad_port(s):
    assert s.put(f"{API}/streamdeck/satellite", json={"enabled": False, "port": 80}).status_code == 422


def test_layout_save_with_live_actions(s):
    lay = s.get(f"{API}/streamdeck/layouts").json()["layouts"]
    import copy
    new = copy.deepcopy(lay)
    keys = new["mini"]["pages"][0]["keys"]
    old = keys[5]
    keys[5] = {**old, "action": "live_toggle", "label": "TEST_LIVE"}
    try:
        r = s.put(f"{API}/streamdeck/layouts", json={"layouts": new})
        assert r.status_code == 200
        got = s.get(f"{API}/streamdeck/layouts").json()["layouts"]
        assert got["mini"]["pages"][0]["keys"][5]["action"] == "live_toggle"
    finally:
        s.put(f"{API}/streamdeck/layouts", json={"layouts": lay})
