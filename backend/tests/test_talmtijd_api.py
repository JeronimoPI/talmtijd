# Talmtijd backend regression tests: auth, timer commands, settings, profiles, displays (WS), streamdeck, backup
# All tests are module-level functions so xdist (loadscope) runs them on one worker sequentially (shared global timer).
import asyncio
import json
import os
import time
import uuid

import pytest
import requests
import websockets

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL").rstrip("/")
API = f"{BASE_URL}/api"
WS = BASE_URL.replace("https://", "wss://").replace("http://", "ws://")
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


def cmd(s, c, sec=None):
    r = s.post(f"{API}/timer/command", json={"command": c, "seconds": sec})
    assert r.status_code == 200, r.text
    return r.json()


# --- system / auth ---
def test_health_info_docs():
    assert requests.get(f"{API}/health").json()["ok"] is True
    i = requests.get(f"{API}/info").json()
    assert i["app"] == "talmtijd" and i["master_id"].startswith("M-")
    assert requests.get(f"{API}/docs").status_code == 200
    assert "/api/timer/command" in requests.get(f"{API}/openapi.json").json()["paths"]


def test_login_wrong_pin():
    assert requests.post(f"{API}/auth/login", json={"pin": "0000"}).status_code == 401


def test_auth_check(s):
    assert s.get(f"{API}/auth/check").status_code == 200
    assert requests.get(f"{API}/auth/check").status_code == 401


def test_state_public():
    st = requests.get(f"{API}/state").json()
    for k in ("status", "duration_ms", "remaining_ms", "server_ts", "blackout", "seq"):
        assert k in st


def test_command_no_auth_401():
    r = requests.post(f"{API}/timer/command", json={"command": "start"})
    assert r.status_code == 401


def test_command_with_api_key(s):
    key = s.get(f"{API}/settings").json()["api_key"]
    r = requests.post(f"{API}/timer/command", json={"command": "select", "seconds": 45}, headers={"X-API-Key": key})
    assert r.status_code == 200 and r.json()["duration_ms"] == 45000 and r.json()["status"] == "stopped"
    bad = requests.post(f"{API}/timer/command", json={"command": "start"}, headers={"X-API-Key": "nope"})
    assert bad.status_code == 401


# --- timer state machine ---
def test_timer_flow(s):
    st = cmd(s, "select", 30)
    assert st["status"] == "stopped" and st["remaining_ms"] == 30000
    st = cmd(s, "start"); assert st["status"] == "running"
    time.sleep(1.2)
    st = cmd(s, "pause"); assert st["status"] == "paused" and 27000 < st["remaining_ms"] < 29500
    paused_rem = st["remaining_ms"]
    time.sleep(0.5)
    assert requests.get(f"{API}/state").json()["remaining_ms"] == paused_rem
    st = cmd(s, "resume"); assert st["status"] == "running"
    st = cmd(s, "stop"); assert st["status"] == "stopped" and st["remaining_ms"] < 30000
    st = cmd(s, "reset"); assert st["remaining_ms"] == 30000 and st["status"] == "stopped"
    st = cmd(s, "restart"); assert st["status"] == "running" and st["remaining_ms"] > 29000
    st = cmd(s, "adjust", 10); assert st["remaining_ms"] > 39000
    st = cmd(s, "adjust", -10); assert st["remaining_ms"] < 31000
    st = cmd(s, "toggle"); assert st["status"] == "paused"
    st = cmd(s, "toggle"); assert st["status"] == "running"
    cmd(s, "stop")


def test_timer_never_negative_and_finished(s):
    cmd(s, "set", 2)
    cmd(s, "start")
    time.sleep(3)
    st = requests.get(f"{API}/state").json()
    assert st["status"] == "finished" and st["remaining_ms"] == 0
    st = cmd(s, "adjust", -10)
    assert st["remaining_ms"] == 0
    st = cmd(s, "restart")
    assert st["status"] == "running"
    st = cmd(s, "adjust", -30)
    assert st["remaining_ms"] == 0 and st["status"] == "finished"


def test_blackout_show(s):
    assert cmd(s, "blackout")["blackout"] is True
    assert cmd(s, "show")["blackout"] is False
    assert cmd(s, "blackout_toggle")["blackout"] is True
    assert cmd(s, "blackout_toggle")["blackout"] is False


def test_command_validation(s):
    assert s.post(f"{API}/timer/command", json={"command": "foo"}).status_code == 400
    assert s.post(f"{API}/timer/command", json={"command": "select", "seconds": 0}).status_code == 400
    assert s.post(f"{API}/timer/command", json={"command": "set", "seconds": -5}).status_code == 400
    cmd(s, "select", 60)


# --- settings ---
def test_settings_update_and_revert(s):
    orig = s.get(f"{API}/settings").json()
    assert "pin_hash" not in orig and "pin_salt" not in orig
    r = s.put(f"{API}/settings", json={"master_name": "TEST_Master", "presets": [15, 30, 0, -5]})
    assert r.status_code == 200
    got = s.get(f"{API}/settings").json()
    assert got["master_name"] == "TEST_Master" and got["presets"] == [15, 30]
    assert s.put(f"{API}/settings", json={"sync_loss_mode": "bogus"}).status_code == 400
    s.put(f"{API}/settings", json={"master_name": orig["master_name"], "presets": orig["presets"]})
    assert s.get(f"{API}/settings").json()["presets"] == orig["presets"]


def test_pin_change_and_back(s):
    assert s.post(f"{API}/settings/pin", json={"current_pin": "9999", "new_pin": "5678"}).status_code == 400
    assert s.post(f"{API}/settings/pin", json={"current_pin": PIN, "new_pin": "12"}).status_code == 422
    assert s.post(f"{API}/settings/pin", json={"current_pin": PIN, "new_pin": "5678"}).status_code == 200
    try:
        assert requests.post(f"{API}/auth/login", json={"pin": "5678"}).status_code == 200
        assert requests.post(f"{API}/auth/login", json={"pin": PIN}).status_code == 401
    finally:
        r = s.post(f"{API}/settings/pin", json={"current_pin": "5678", "new_pin": PIN})
        assert r.status_code == 200
    assert requests.post(f"{API}/auth/login", json={"pin": PIN}).status_code == 200


def test_apikey_regenerate(s):
    old = s.get(f"{API}/settings").json()["api_key"]
    new = s.post(f"{API}/settings/apikey/regenerate").json()["api_key"]
    assert new != old
    assert requests.post(f"{API}/timer/command", json={"command": "show"}, headers={"X-API-Key": old}).status_code == 401
    assert requests.post(f"{API}/timer/command", json={"command": "show"}, headers={"X-API-Key": new}).status_code == 200


# --- profiles ---
def test_profiles_crud(s):
    lst = s.get(f"{API}/profiles").json()
    ids = [p["id"] for p in lst]
    assert {"atleet", "jury", "publiek"} <= set(ids)
    r = s.post(f"{API}/profiles", json={"name": "TEST_Prof", "bg_color": "#112233"})
    assert r.status_code == 200
    p = r.json(); pid = p["id"]
    assert "_id" not in p and p["warn_threshold_s"] == 15
    try:
        u = s.put(f"{API}/profiles/{pid}", json={"name": "TEST_Prof2", "warn_threshold_s": 20})
        assert u.status_code == 200 and u.json()["name"] == "TEST_Prof2"
        got = [x for x in s.get(f"{API}/profiles").json() if x["id"] == pid][0]
        assert got["warn_threshold_s"] == 20 and got["bg_color"] == "#112233"
        assert s.put(f"{API}/profiles/nonexistent", json={"name": "x"}).status_code == 404
        default = s.get(f"{API}/settings").json()["default_profile_id"]
        assert s.delete(f"{API}/profiles/{default}").status_code == 400
    finally:
        assert s.delete(f"{API}/profiles/{pid}").status_code == 200
    assert pid not in [x["id"] for x in s.get(f"{API}/profiles").json()]


# --- displays via websocket ---
def test_display_ws_register_and_manage(s):
    did = "TEST_" + uuid.uuid4().hex[:6].upper()

    async def run():
        async with websockets.connect(f"{WS}/api/ws/display?display_id={did}") as ws:
            msgs = [json.loads(await asyncio.wait_for(ws.recv(), 5)) for _ in range(2)]
            types = [m["type"] for m in msgs]
            assert "config" in types and "state" in types
            await ws.send(json.dumps({"type": "hello", "hostname": "TEST_host", "version": "1.0.0"}))
            await ws.send(json.dumps({"type": "ping", "t0": 1}))
            await asyncio.sleep(1)
            lst = s.get(f"{API}/displays").json()
            d = [x for x in lst if x["id"] == did]
            assert d and d[0]["online"] is True
            # rename + profile
            r = s.patch(f"{API}/displays/{did}", json={"name": "TEST_Scherm", "profile_id": "jury"})
            assert r.status_code == 200 and r.json()["name"] == "TEST_Scherm"
            got_cfg = None
            for _ in range(20):
                m = json.loads(await asyncio.wait_for(ws.recv(), 5))
                if m["type"] == "config" and m["profile"]["id"] == "jury":
                    got_cfg = m; break
            assert got_cfg and got_cfg["profile"]["title_text"] == "JURY"
            assert s.post(f"{API}/displays/{did}/action", json={"action": "identify"}).status_code == 200
            found = False
            for _ in range(20):
                m = json.loads(await asyncio.wait_for(ws.recv(), 5))
                if m["type"] == "action" and m["action"] == "identify":
                    found = True; break
            assert found
            assert s.post(f"{API}/displays/{did}/action", json={"action": "bogus"}).status_code == 400
            assert s.delete(f"{API}/displays/{did}").status_code == 200
            assert did not in [x["id"] for x in s.get(f"{API}/displays").json()]

    asyncio.run(run())
    assert s.patch(f"{API}/displays/{did}", json={"name": "x"}).status_code == 404
    assert s.post(f"{API}/displays/{did}/action", json={"action": "identify"}).status_code == 409


def test_control_ws_requires_token(token):
    async def run():
        async with websockets.connect(f"{WS}/api/ws/control?token=bad") as ws:
            m = json.loads(await asyncio.wait_for(ws.recv(), 5))
            assert m["type"] == "unauthorized"
        async with websockets.connect(f"{WS}/api/ws/control?token={token}") as ws:
            m = json.loads(await asyncio.wait_for(ws.recv(), 5))
            assert m["type"] == "state"
    asyncio.run(run())


# --- streamdeck ---
def test_streamdeck(s):
    st = s.get(f"{API}/streamdeck/status").json()
    assert st["available"] is False or isinstance(st.get("devices"), list)
    lay = s.get(f"{API}/streamdeck/layouts").json()["layouts"]
    assert set(lay) == {"mini", "mk2", "xl"}
    assert len(lay["mini"]["pages"][0]["keys"]) == 6
    assert len(lay["mk2"]["pages"][0]["keys"]) == 15
    assert len(lay["xl"]["pages"][0]["keys"]) == 32
    assert s.put(f"{API}/streamdeck/layouts", json={"layouts": {"bogus": {"pages": []}}}).status_code == 400
    orig = json.loads(json.dumps(lay))
    lay["mini"]["pages"][0]["keys"][2]["label"] = "TEST_KEY"
    assert s.put(f"{API}/streamdeck/layouts", json={"layouts": lay}).status_code == 200
    assert s.get(f"{API}/streamdeck/layouts").json()["layouts"]["mini"]["pages"][0]["keys"][2]["label"] == "TEST_KEY"
    s.put(f"{API}/streamdeck/layouts", json={"layouts": orig})


# --- backup/restore ---
def test_backup_restore(s):
    b = s.get(f"{API}/backup").json()
    assert b["app"] == "talmtijd" and "pin_hash" not in b["settings"] and b["profiles"]
    assert s.post(f"{API}/restore", json={"app": "other"}).status_code == 400
    r = s.post(f"{API}/restore", json=b)
    assert r.status_code == 200
    after = s.get(f"{API}/profiles").json()
    assert len(after) == len(b["profiles"])
