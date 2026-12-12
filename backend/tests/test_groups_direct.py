# Display groups (CRUD, group actions, auth) + per-screen blackout + direct Master fallback (WS) tests
import asyncio
import json
import os
import time
import uuid

import pytest
import requests
import websockets

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "").rstrip("/")
if not BASE_URL:
    for line in open("/app/frontend/.env"):
        if line.startswith("REACT_APP_BACKEND_URL="):
            BASE_URL = line.split("=", 1)[1].strip().rstrip("/")
WS_BASE = BASE_URL.replace("https://", "wss://").replace("http://", "ws://")
M2 = "M-35D753"
M2_WS = "ws://localhost:8002"

CREATED_SCREENS, CREATED_GROUPS = [], []


@pytest.fixture(scope="module")
def H():
    r = requests.post(f"{BASE_URL}/api/auth/login", json={"pin": "1234"})
    if r.status_code != 200:
        pytest.skip("admin login failed")
    yield {"Authorization": "Bearer " + r.json()["token"]}
    for sid in CREATED_SCREENS:
        requests.delete(f"{BASE_URL}/api/registry/screens/{sid}", headers={"Authorization": "Bearer " + r.json()["token"]})
    for gid in CREATED_GROUPS:
        requests.delete(f"{BASE_URL}/api/registry/groups/{gid}", headers={"Authorization": "Bearer " + r.json()["token"]})


def new_screen(name="TEST_grp"):
    sid = str(uuid.uuid4())
    r = requests.post(f"{BASE_URL}/api/screens/announce", json={"uuid": sid, "name": name})
    assert r.status_code == 200, r.text
    CREATED_SCREENS.append(sid)
    return sid, r.json()["token"]


def new_group(H, name=None):
    r = requests.post(f"{BASE_URL}/api/registry/groups", json={"name": name or f"TEST_G {uuid.uuid4().hex[:6]}"}, headers=H)
    assert r.status_code == 200, r.text
    CREATED_GROUPS.append(r.json()["id"])
    return r.json()


def group_of(H, gid):
    return [g for g in requests.get(f"{BASE_URL}/api/registry/groups", headers=H).json() if g["id"] == gid][0]


def local_mid(H):
    return [m["id"] for m in requests.get(f"{BASE_URL}/api/registry/masters", headers=H).json() if m.get("local")][0]


async def recv(ws, pred, timeout=6):
    end = time.time() + timeout
    while time.time() < end:
        m = json.loads(await asyncio.wait_for(ws.recv(), max(0.1, end - time.time())))
        if pred(m):
            return m
    raise TimeoutError


# ---------- Groups CRUD ----------
class TestGroupsCRUD:
    def test_auth_required(self):
        assert requests.get(f"{BASE_URL}/api/registry/groups").status_code == 401
        assert requests.post(f"{BASE_URL}/api/registry/groups", json={"name": "x"}).status_code == 401

    def test_create_list_rename_dup(self, H):
        g = new_group(H, "TEST_Jury A " + uuid.uuid4().hex[:4])
        assert g["id"].startswith("G-") and g["name"].startswith("TEST_Jury A")
        gl = group_of(H, g["id"])
        assert gl["count"] == 0 and gl["online"] == 0 and gl["blackout"] is False and gl["master_id"] is None
        assert requests.post(f"{BASE_URL}/api/registry/groups", json={"name": g["name"]}, headers=H).json()["detail"] == "group_exists"
        g2 = new_group(H)
        r = requests.patch(f"{BASE_URL}/api/registry/groups/{g2['id']}", json={"name": g["name"]}, headers=H)
        assert r.status_code == 409
        r = requests.patch(f"{BASE_URL}/api/registry/groups/{g2['id']}", json={"name": g2["name"] + "R"}, headers=H)
        assert r.status_code == 200
        assert group_of(H, g2["id"])["name"] == g2["name"] + "R"
        assert requests.patch(f"{BASE_URL}/api/registry/groups/G-nope", json={"name": "zz" + uuid.uuid4().hex}, headers=H).status_code == 404

    def test_whitespace_name(self, H):
        r = requests.post(f"{BASE_URL}/api/registry/groups", json={"name": "   "}, headers=H)
        if r.status_code == 200:
            CREATED_GROUPS.append(r.json()["id"])
        print("whitespace-only group name ->", r.status_code, r.text)

    def test_delete_keeps_screens(self, H):
        g = new_group(H)
        sid, _ = new_screen()
        assert requests.patch(f"{BASE_URL}/api/registry/screens/{sid}", json={"group": g["id"]}, headers=H).status_code == 200
        assert group_of(H, g["id"])["count"] == 1
        assert requests.delete(f"{BASE_URL}/api/registry/groups/{g['id']}", headers=H).status_code == 200
        assert g["id"] not in [x["id"] for x in requests.get(f"{BASE_URL}/api/registry/groups", headers=H).json()]
        sc = [s for s in requests.get(f"{BASE_URL}/api/registry/screens", headers=H).json() if s["id"] == sid]
        assert sc and sc[0]["group"] == ""

    def test_unknown_group_400(self, H):
        sid, _ = new_screen()
        assert requests.patch(f"{BASE_URL}/api/registry/screens/{sid}", json={"group": "G-nope"}, headers=H).status_code == 400

    def test_operator_forbidden(self, H):
        assert requests.post(f"{BASE_URL}/api/settings/operator-pin", json={"pin": "5678"}, headers=H).status_code == 200
        try:
            r = requests.post(f"{BASE_URL}/api/auth/login", json={"pin": "5678"})
            assert r.status_code == 200
            OH = {"Authorization": "Bearer " + r.json()["token"]}
            assert requests.get(f"{BASE_URL}/api/registry/groups", headers=OH).status_code == 403
            assert requests.post(f"{BASE_URL}/api/registry/groups", json={"name": "TEST_op"}, headers=OH).status_code == 403
            assert requests.post(f"{BASE_URL}/api/registry/groups/G-x/action", json={"action": "show"}, headers=OH).status_code == 403
        finally:
            requests.post(f"{BASE_URL}/api/settings/operator-pin", json={"pin": ""}, headers=H)


# ---------- Group actions ----------
class TestGroupActions:
    def test_actions(self, H):
        g = new_group(H)
        gid = g["id"]
        s1, _ = new_screen("TEST_g1")
        s2, _ = new_screen("TEST_g2")
        s3, _ = new_screen("TEST_g3")
        for s in (s1, s2, s3):
            requests.patch(f"{BASE_URL}/api/registry/screens/{s}", json={"group": gid}, headers=H).raise_for_status()
        requests.post(f"{BASE_URL}/api/registry/screens/{s3}/action", json={"action": "block"}, headers=H).raise_for_status()
        url = f"{BASE_URL}/api/registry/groups/{gid}/action"
        assert requests.post(url, json={"action": "nuke"}, headers=H).status_code == 400
        assert requests.post(url, json={"action": "assign"}, headers=H).status_code == 400
        assert requests.post(f"{BASE_URL}/api/registry/groups/G-nope/action", json={"action": "show"}, headers=H).status_code == 404
        r = requests.post(url, json={"action": "approve"}, headers=H).json()
        assert r == {"done": 2, "errors": {}}, r
        r = requests.post(url, json={"action": "approve"}, headers=H).json()
        assert r["done"] == 0
        lm = local_mid(H)
        r = requests.post(url, json={"action": "assign", "master_id": lm}, headers=H).json()
        assert r["done"] == 2 and s3 in r["errors"], r  # blocked screen errors
        gl = group_of(H, gid)
        assert gl["count"] == 3 and gl["master_id"] == "mixed"  # blocked member has None
        requests.patch(f"{BASE_URL}/api/registry/screens/{s3}", json={"group": ""}, headers=H).raise_for_status()
        assert group_of(H, gid)["master_id"] == lm
        r = requests.post(url, json={"action": "blackout"}, headers=H).json()
        assert r["done"] == 2
        assert group_of(H, gid)["blackout"] is True
        requests.post(f"{BASE_URL}/api/registry/screens/{s1}/action", json={"action": "show"}, headers=H).raise_for_status()
        assert group_of(H, gid)["blackout"] is False  # only true if all blackout
        r = requests.post(url, json={"action": "show"}, headers=H).json()
        assert r["done"] == 2
        r = requests.post(url, json={"action": "identify"}, headers=H).json()
        assert r == {"done": 0, "errors": {}}  # offline members skipped
        r = requests.post(url, json={"action": "unassign"}, headers=H).json()
        assert r["done"] == 2
        assert group_of(H, gid)["master_id"] is None


# ---------- WS: per-screen blackout + direct fallback ----------
class TestWS:
    def test_screen_blackout_ws(self, H):
        async def run():
            sid, tok = new_screen("TEST_bo")
            requests.post(f"{BASE_URL}/api/registry/screens/{sid}/action", json={"action": "approve"}, headers=H).raise_for_status()
            requests.patch(f"{BASE_URL}/api/registry/screens/{sid}", json={"master_id": local_mid(H)}, headers=H).raise_for_status()
            async with websockets.connect(f"{WS_BASE}/api/ws/screen?id={sid}&token={tok}") as ws:
                sc = await recv(ws, lambda m: m["type"] == "screen")
                assert sc["blackout"] is False and sc["direct"] is None
                g = new_group(H)
                requests.patch(f"{BASE_URL}/api/registry/screens/{sid}", json={"group": g["id"]}, headers=H).raise_for_status()
                assert group_of(H, g["id"])["online"] == 1
                requests.post(f"{BASE_URL}/api/registry/screens/{sid}/action", json={"action": "blackout"}, headers=H).raise_for_status()
                await recv(ws, lambda m: m["type"] == "screen" and m["blackout"] is True)
                requests.post(f"{BASE_URL}/api/registry/screens/{sid}/action", json={"action": "show"}, headers=H).raise_for_status()
                await recv(ws, lambda m: m["type"] == "screen" and m["blackout"] is False)
                r = requests.post(f"{BASE_URL}/api/registry/groups/{g['id']}/action", json={"action": "identify"}, headers=H).json()
                assert r["done"] == 1
                await recv(ws, lambda m: m["type"] == "action" and m["action"] == "identify")
        asyncio.run(run())

    def test_direct_fallback(self, H):
        try:
            requests.get("http://localhost:8002/api/", timeout=2)
        except Exception:
            pytest.skip("Master 02 not running")

        async def run():
            sid, tok = new_screen("TEST_direct")
            requests.post(f"{BASE_URL}/api/registry/screens/{sid}/action", json={"action": "approve"}, headers=H).raise_for_status()
            requests.patch(f"{BASE_URL}/api/registry/screens/{sid}", json={"master_id": M2}, headers=H).raise_for_status()
            async with websockets.connect(f"{WS_BASE}/api/ws/screen?id={sid}&token={tok}") as ws:
                sc = await recv(ws, lambda m: m["type"] == "screen")
                assert sc["direct"]["url"] == "http://localhost:8002" and sc["master"]["id"] == M2
                rev, key = sc["rev"], sc["direct"]["key"]
                await asyncio.sleep(0.5)
                async with websockets.connect(f"{M2_WS}/api/ws/direct?id={sid}&rev={rev}&key=bad") as b:
                    assert (await recv(b, lambda m: True))["type"] == "unauthorized"
                async with websockets.connect(f"{M2_WS}/api/ws/direct?id={sid}&rev={rev - 1}&key={key}") as b:
                    assert (await recv(b, lambda m: True))["type"] == "unauthorized"
                dws = await websockets.connect(f"{M2_WS}/api/ws/direct?id={sid}&rev={rev}&key={key}")
                t0 = time.time()
                n = 0
                while n < 3:
                    m = await recv(dws, lambda m: m["type"] == "state")
                    assert m["rev"] == rev
                    n += 1
                assert time.time() - t0 < 4.5
                # unassign -> revoked
                requests.post(f"{BASE_URL}/api/registry/screens/{sid}/action", json={"action": "unassign"}, headers=H).raise_for_status()
                assert (await recv(dws, lambda m: m["type"] == "revoked"))["type"] == "revoked"
                with pytest.raises(Exception):
                    for _ in range(5):
                        await asyncio.wait_for(dws.recv(), 3)
                sc2 = await recv(ws, lambda m: m["type"] == "screen" and m["master"] is None)
                assert sc2["direct"] is None
                # old key with new rev not accepted
                async with websockets.connect(f"{M2_WS}/api/ws/direct?id={sid}&rev={sc2['rev']}&key={key}") as b:
                    assert (await recv(b, lambda m: True))["type"] == "unauthorized"
        asyncio.run(run())
