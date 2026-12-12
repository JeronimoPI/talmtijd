# Talmtijd iteration 3: central display registry, roles, watchdog, offline updates
import asyncio
import io
import json
import os
import time
import uuid as uuidlib
import zipfile

import pytest
import requests
import websockets

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL").rstrip("/")
API = f"{BASE_URL}/api"
WS = BASE_URL.replace("https", "wss", 1)
PIN = "1234"
CREATED = []


def xff():
    return {"X-Forwarded-For": f"10.{int(time.time()) % 250}.{uuidlib.uuid4().int % 250}.{uuidlib.uuid4().int % 250}"}


def announce(name="TEST_scr", headers=None):
    uid = str(uuidlib.uuid4())
    r = requests.post(f"{API}/screens/announce", json={"uuid": uid, "name": name}, headers=headers or xff())
    if r.status_code == 200:
        CREATED.append(uid)
    return uid, r


@pytest.fixture(scope="module")
def s():
    r = requests.post(f"{API}/auth/login", json={"pin": PIN})
    if r.status_code != 200:
        pytest.skip("login failed")
    se = requests.Session()
    se.headers.update({"Authorization": f"Bearer {r.json()['token']}"})
    yield se
    for sid in CREATED:
        se.delete(f"{API}/registry/screens/{sid}")
    se.post(f"{API}/settings/operator-pin", json={"pin": ""})


@pytest.fixture(scope="module")
def local_id():
    return requests.get(f"{API}/info").json()["master_id"]


async def collect(ws, secs):
    out = []
    end = time.time() + secs
    while time.time() < end:
        try:
            out.append(json.loads(await asyncio.wait_for(ws.recv(), max(0.05, end - time.time()))))
        except (asyncio.TimeoutError, websockets.exceptions.ConnectionClosed):
            break
    return out


def screen_ws(uid, token):
    return websockets.connect(f"{WS}/api/ws/screen?id={uid}&token={token}", open_timeout=15)


# --- announce ---
def test_announce_and_duplicate(s):
    uid, r = announce("TEST_dup")
    assert r.status_code == 200
    d = r.json()
    assert d["status"] == "pending" and len(d["short_code"]) == 6 and len(d["token"]) > 20
    r2 = requests.post(f"{API}/screens/announce", json={"uuid": uid, "name": "TEST_dup2"}, headers=xff())
    assert r2.status_code == 409
    lst = s.get(f"{API}/registry/screens").json()
    me = [x for x in lst if x["id"] == uid][0]
    assert me["name"] == "TEST_dup" and "cred_hash" not in me and "_id" not in me


def test_announce_rate_limit(s):  # s fixture ensures CREATED cleanup
    h = xff()
    codes = [announce("TEST_rl", h)[1].status_code for _ in range(22)]  # limit: 20 per minute per network hop
    assert set(codes) <= {200, 429} and codes[0] == 200, codes
    assert codes[-1] == 429 and codes.index(429) <= 20, codes


# --- auth/roles ---
def test_registry_requires_auth():
    for path in ("/registry/screens", "/registry/masters"):
        assert requests.get(f"{API}{path}").status_code == 401


def test_operator_role_forbidden(s):
    r = s.post(f"{API}/settings/operator-pin", json={"pin": "5678"})
    assert r.status_code == 200 and r.json()["enabled"] is True
    lg = requests.post(f"{API}/auth/login", json={"pin": "5678"})
    assert lg.status_code == 200 and lg.json()["role"] == "operator"
    h = {"Authorization": f"Bearer {lg.json()['token']}"}
    assert requests.get(f"{API}/registry/screens", headers=h).status_code == 403
    assert requests.get(f"{API}/registry/masters", headers=h).status_code == 403
    assert requests.get(f"{API}/updates", headers=h).status_code == 403
    assert requests.put(f"{API}/settings", json={"master_name": "x"}, headers=h).status_code == 403
    assert requests.get(f"{API}/auth/check", headers=h).json()["role"] == "operator"
    st = requests.get(f"{API}/state").json()
    assert requests.post(f"{API}/timer/command", json={"command": "pause" if st["status"] == "running" else "reset"}, headers=h).status_code == 200
    r = s.post(f"{API}/settings/operator-pin", json={"pin": ""})
    assert r.status_code == 200 and r.json()["enabled"] is False
    assert requests.post(f"{API}/auth/login", json={"pin": "5678"}).status_code == 401


# --- websocket security ---
def test_ws_wrong_token():
    uid, r = announce("TEST_badtok")

    async def run():
        async with screen_ws(uid, "wrong") as ws:
            return await collect(ws, 3)
    msgs = asyncio.run(run())
    assert msgs and msgs[0]["type"] == "unauthorized"


def test_pending_only_screen_msgs_and_assign_409(s, local_id):
    uid, r = announce("TEST_pending")
    tok = r.json()["token"]

    async def run():
        async with screen_ws(uid, tok) as ws:
            msgs = await collect(ws, 4)
            a = s.patch(f"{API}/registry/screens/{uid}", json={"master_id": local_id})
            msgs += await collect(ws, 2)
            return msgs, a.status_code
    msgs, code = asyncio.run(run())
    assert code == 409
    types = {m["type"] for m in msgs}
    assert types == {"screen"}, types
    assert msgs[0]["status"] == "pending" and msgs[0]["master"] is None


# --- full lifecycle ---
def test_lifecycle(s, local_id):
    uid, r = announce("TEST_life")
    tok = r.json()["token"]

    async def run():
        res = {}
        async with screen_ws(uid, tok) as ws:
            await collect(ws, 1.5)
            assert s.post(f"{API}/registry/screens/{uid}/action", json={"action": "approve"}).status_code == 200
            m = await collect(ws, 2)
            res["approve"] = m
            assert s.patch(f"{API}/registry/screens/{uid}", json={"master_id": local_id}).status_code == 200
            res["assign"] = await collect(ws, 2.5)
            await ws.send(json.dumps({"type": "status", "render_lag_ms": 10}))
            res["kiosk"] = s.post(f"{API}/registry/screens/{uid}/action", json={"action": "reboot"}).status_code
            assert s.post(f"{API}/registry/screens/{uid}/action", json={"action": "identify"}).status_code == 200
            assert s.post(f"{API}/registry/screens/{uid}/action", json={"action": "identify_off"}).status_code == 200
            res["identify"] = await collect(ws, 1.5)
            lst = s.get(f"{API}/registry/screens").json()
            res["row"] = [x for x in lst if x["id"] == uid][0]
            ms = s.get(f"{API}/registry/masters").json()
            res["master"] = [x for x in ms if x["id"] == local_id][0]
            assert s.post(f"{API}/registry/screens/{uid}/action", json={"action": "unassign"}).status_code == 200
            res["unassign"] = await collect(ws, 1.5)
            assert s.post(f"{API}/registry/screens/{uid}/action", json={"action": "block"}).status_code == 200
            res["block"] = await collect(ws, 2)
            res["closed_after_block"] = ws.close_code is not None or ws.state.name == "CLOSED"
        async with screen_ws(uid, tok) as ws2:
            res["reconnect_blocked"] = await collect(ws2, 2)
        assert s.post(f"{API}/registry/screens/{uid}/action", json={"action": "unblock"}).status_code == 200
        async with screen_ws(uid, tok) as ws3:
            res["after_unblock"] = await collect(ws3, 1.5)
            assert s.delete(f"{API}/registry/screens/{uid}").status_code == 200
            res["removed"] = await collect(ws3, 2)
        async with screen_ws(uid, tok) as ws4:
            res["after_remove"] = await collect(ws4, 2)
        return res
    res = asyncio.run(run())
    ap = [m for m in res["approve"] if m["type"] == "screen"]
    assert ap and ap[-1]["status"] == "approved" and ap[-1]["master"] is None
    assert not [m for m in res["approve"] if m["type"] in ("state", "config")]
    a = res["assign"]
    scr = [m for m in a if m["type"] == "screen"][-1]
    assert scr["master"]["id"] == local_id
    rev = scr["rev"]
    assert any(m["type"] == "config" and m["rev"] == rev for m in a)
    states = [m for m in a if m["type"] == "state"]
    assert states and all(m["master_id"] == local_id and m["rev"] == rev for m in states)
    assert res["kiosk"] == 409
    acts = [m.get("action") for m in res["identify"] if m["type"] == "action"]
    assert acts == ["identify", "identify_off"]
    assert res["row"]["online"] is True and res["row"]["master_id"] == local_id and res["row"]["render_lag_ms"] == 10
    assert res["master"]["online"] is True and res["master"]["screens_assigned"] >= 1
    un = [m for m in res["unassign"] if m["type"] == "screen"][-1]
    assert un["master"] is None and un["rev"] > rev
    assert res["closed_after_block"]
    rb = res["reconnect_blocked"]
    assert rb and rb[0]["type"] == "screen" and rb[0]["status"] == "blocked"
    assert res["after_unblock"][0]["status"] == "pending"
    assert any(m["type"] == "removed" for m in res["removed"])
    assert res["after_remove"][0]["type"] == "unauthorized"
    CREATED.remove(uid)


def test_bulk(s, local_id):
    ids = [announce(f"TEST_bulk{i}")[0] for i in range(2)]
    r = s.post(f"{API}/registry/screens/bulk", json={"ids": ids, "action": "assign", "master_id": local_id})
    assert r.json()["done"] == 0 and len(r.json()["errors"]) == 2
    assert s.post(f"{API}/registry/screens/bulk", json={"ids": ids, "action": "approve"}).json()["done"] == 2
    assert s.post(f"{API}/registry/screens/bulk", json={"ids": ids, "action": "assign", "master_id": local_id}).json()["done"] == 2
    lst = {x["id"]: x for x in s.get(f"{API}/registry/screens").json()}
    assert all(lst[i]["status"] == "approved" and lst[i]["master_id"] == local_id for i in ids)
    assert s.post(f"{API}/registry/screens/bulk", json={"ids": ids, "action": "remove"}).json()["done"] == 2
    lst = {x["id"] for x in s.get(f"{API}/registry/screens").json()}
    assert not (set(ids) & lst)
    for i in ids:
        CREATED.remove(i)


def test_local_master_protected(s, local_id):
    assert s.delete(f"{API}/registry/masters/{local_id}").status_code == 400
    assert s.patch(f"{API}/registry/masters/{local_id}", json={"blocked": True}).status_code == 400


def test_old_display_ws_use_screen():
    async def run():
        async with websockets.connect(f"{WS}/api/ws/display?display_id=x", open_timeout=15) as ws:
            return await collect(ws, 2)
    msgs = asyncio.run(run())
    assert msgs[0]["type"] == "use_screen" and msgs[0]["url"] == "/screen"


def test_master_ws_bad_key(local_id):
    async def run():
        async with websockets.connect(f"{WS}/api/ws/master?id=M-TESTX&key=bad", open_timeout=15) as ws:
            return await collect(ws, 2)
    assert asyncio.run(run())[0]["type"] == "unauthorized"


def test_watchdog_silent_screen(s):
    uid, r = announce("TEST_wd")
    tok = r.json()["token"]

    async def run():
        async with screen_ws(uid, tok) as ws:
            t0 = time.time()
            try:
                while time.time() - t0 < 30:
                    await asyncio.wait_for(ws.recv(), 30)
            except Exception:
                pass
            return time.time() - t0
    took = asyncio.run(run())
    assert 14 <= took < 29, took


# --- settings ---
def test_settings_persistence_and_auto_recover(s):
    orig = s.get(f"{API}/settings").json()
    assert s.put(f"{API}/settings", json={"screen_persistence": "bogus"}).status_code == 400
    r = s.put(f"{API}/settings", json={"screen_persistence": "pool", "auto_recover": False})
    assert r.status_code == 200
    g = s.get(f"{API}/settings").json()
    assert g["screen_persistence"] == "pool" and g["auto_recover"] is False
    s.put(f"{API}/settings", json={"screen_persistence": orig.get("screen_persistence", "remember"), "auto_recover": orig.get("auto_recover", True)})


# --- updates ---
def test_updates_status(s):
    d = s.get(f"{API}/updates").json()
    assert d["current_version"] == "1.2.0" and d["can_apply"] is False and d["reason"]
    assert s.post(f"{API}/updates/apply", json={"version": "9.9.9", "confirm": True}).status_code == 409
    assert s.post(f"{API}/updates/apply", json={"version": "9.9.9", "confirm": False}).status_code == 400


def test_updates_upload_invalid(s):
    r = s.post(f"{API}/updates/upload", files={"file": ("bad.zip", b"not a zip", "application/zip")})
    assert r.status_code == 400
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("hello.txt", "x")
    r = s.post(f"{API}/updates/upload", files={"file": ("nomani.zip", buf.getvalue(), "application/zip")})
    assert r.status_code == 400
    r = s.post(f"{API}/updates/upload", files={"file": ("x.exe", b"MZ", "application/octet-stream")})
    assert r.status_code == 400
    assert requests.post(f"{API}/updates/upload", files={"file": ("bad.zip", b"x")}).status_code == 401
