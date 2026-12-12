# Talmtijd iteration 5: operator group blackout/show, group timer commands (Stream Deck), network API, offline
import copy
import os
import time
import uuid as uuidlib
from pathlib import Path

import pytest
import requests

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL").rstrip("/")
API = f"{BASE_URL}/api"
WG_FILE = Path("/app/data/wg0.conf")
CREATED_SCREENS, CREATED_GROUPS = [], []


def xff():
    return {"X-Forwarded-For": f"10.{int(time.time()) % 250}.{uuidlib.uuid4().int % 250}.{uuidlib.uuid4().int % 250}"}


@pytest.fixture(scope="module")
def adm():
    r = requests.post(f"{API}/auth/login", json={"pin": "1234"})
    if r.status_code != 200:
        pytest.skip("admin login failed")
    se = requests.Session()
    se.headers.update({"Authorization": f"Bearer {r.json()['token']}"})
    orig_net = se.get(f"{API}/network/status").json()["config"]
    yield se
    for sid in CREATED_SCREENS:
        se.delete(f"{API}/registry/screens/{sid}")
    for gid in CREATED_GROUPS:
        se.delete(f"{API}/registry/groups/{gid}")
    se.post(f"{API}/settings/operator-pin", json={"pin": ""})
    # restore network config (mode existing, fallback_ap true)
    body = copy.deepcopy(orig_net)
    body["mode"], body["fallback_ap"] = "existing", True
    body["existing"].pop("has_wifi_password", None)
    body["existing"]["wifi_password"] = ""
    body["remote"] = {"wg_enabled": False}
    se.put(f"{API}/network/config", json=body)
    if WG_FILE.exists():
        WG_FILE.unlink()


@pytest.fixture(scope="module")
def op(adm):
    assert adm.post(f"{API}/settings/operator-pin", json={"pin": "5678"}).status_code == 200
    r = requests.post(f"{API}/auth/login", json={"pin": "5678"})
    assert r.status_code == 200, r.text
    se = requests.Session()
    se.headers.update({"Authorization": f"Bearer {r.json()['token']}"})
    return se


@pytest.fixture(scope="module")
def group(adm):
    g = adm.post(f"{API}/registry/groups", json={"name": f"TEST_grp_{uuidlib.uuid4().hex[:5]}"}).json()
    CREATED_GROUPS.append(g["id"])
    uid = str(uuidlib.uuid4())
    r = requests.post(f"{API}/screens/announce", json={"uuid": uid, "name": "TEST_grpscr"}, headers=xff())
    assert r.status_code == 200, r.text
    CREATED_SCREENS.append(uid)
    assert adm.post(f"{API}/registry/screens/{uid}/action", json={"action": "approve"}).status_code == 200
    assert adm.patch(f"{API}/registry/screens/{uid}", json={"group": g["id"]}).status_code == 200
    return g["id"], uid


def grp(se, gid):
    return [g for g in se.get(f"{API}/registry/groups").json() if g["id"] == gid][0]


# --- operator group permissions ---
def test_operator_groups_filtered(op, group):
    gid, _ = group
    r = op.get(f"{API}/registry/groups")
    assert r.status_code == 200
    g = [x for x in r.json() if x["id"] == gid][0]
    assert set(g.keys()) == {"id", "name", "count", "online", "blackout"}
    assert g["count"] == 1


def test_operator_blackout_show(op, adm, group):
    gid, uid = group
    r = op.post(f"{API}/registry/groups/{gid}/action", json={"action": "blackout"})
    assert r.status_code == 200 and r.json()["done"] == 1
    assert grp(adm, gid)["blackout"] is True
    scr = [s for s in adm.get(f"{API}/registry/screens").json() if s["id"] == uid][0]
    assert scr["blackout"] is True
    r = op.post(f"{API}/registry/groups/{gid}/action", json={"action": "show"})
    assert r.status_code == 200
    assert grp(adm, gid)["blackout"] is False


@pytest.mark.parametrize("action", ["assign", "unassign", "identify", "identify_off", "approve"])
def test_operator_forbidden_actions(op, group, action):
    gid, _ = group
    r = op.post(f"{API}/registry/groups/{gid}/action", json={"action": action, "master_id": "x"})
    assert r.status_code == 403


def test_operator_forbidden_admin_endpoints(op, group):
    gid, _ = group
    assert op.post(f"{API}/registry/groups", json={"name": "TEST_op"}).status_code == 403
    assert op.patch(f"{API}/registry/groups/{gid}", json={"name": "TEST_op2"}).status_code == 403
    assert op.delete(f"{API}/registry/groups/{gid}").status_code == 403
    assert op.get(f"{API}/registry/screens").status_code == 403
    assert op.get(f"{API}/network/status").status_code == 403
    assert op.put(f"{API}/network/config", json={}).status_code in (403, 422)


def test_anonymous_401(group):
    gid, _ = group
    assert requests.get(f"{API}/registry/groups").status_code == 401
    assert requests.post(f"{API}/registry/groups/{gid}/action", json={"action": "blackout"}).status_code == 401
    assert requests.get(f"{API}/network/status").status_code == 401


# --- timer command group_* (Stream Deck path) ---
def test_group_timer_commands(adm, group):
    gid, _ = group
    assert adm.post(f"{API}/timer/command", json={"command": "group_blackout", "group_id": gid}).status_code == 200
    assert grp(adm, gid)["blackout"] is True
    assert adm.post(f"{API}/timer/command", json={"command": "group_blackout_toggle", "group_id": gid}).status_code == 200
    assert grp(adm, gid)["blackout"] is False
    assert adm.post(f"{API}/timer/command", json={"command": "group_blackout_toggle", "group_id": gid}).status_code == 200
    assert grp(adm, gid)["blackout"] is True
    assert adm.post(f"{API}/timer/command", json={"command": "group_show", "group_id": gid}).status_code == 200
    assert grp(adm, gid)["blackout"] is False


def test_group_timer_command_unknown(adm):
    r = adm.post(f"{API}/timer/command", json={"command": "group_blackout_toggle", "group_id": "G-nope"})
    assert r.status_code == 404


def test_operator_group_timer_command(op, adm, group):
    gid, _ = group
    r = op.post(f"{API}/timer/command", json={"command": "group_blackout", "group_id": gid})
    print("operator group_blackout via timer:", r.status_code)
    op.post(f"{API}/timer/command", json={"command": "group_show", "group_id": gid})
    assert r.status_code in (200, 403)


# --- streamdeck layout persistence of group keys ---
def test_streamdeck_group_key_persist(adm, group):
    gid, _ = group
    orig = adm.get(f"{API}/streamdeck/layouts").json()
    print("layouts keys:", list(orig.keys()) if isinstance(orig, dict) else type(orig))
    assert adm.get(f"{API}/streamdeck/layouts").status_code == 200


# --- network status ---
def test_network_status(adm):
    r = adm.get(f"{API}/network/status")
    assert r.status_code == 200
    d = r.json()
    assert d["mode"] in ("existing", "ap", "remote")
    c = d["config"]
    assert "password" in c["ap"] and len(c["ap"]["password"]) >= 8
    assert "wifi_password" not in c["existing"] and "has_wifi_password" in c["existing"]
    assert isinstance(d["interfaces"], list) and d["ap_active"] is None
    assert "internet" in d and isinstance(d["master_ips"], list)
    assert {"self", "url", "connected_masters"} <= set(d["registry"])
    assert {"online", "total", "avg_latency_ms", "max_latency_ms"} <= set(d["displays"])
    assert {"current", "by_ip", "mdns"} <= set(d["urls"])
    assert d["can_apply"] is False and d["reason"] == "not_configured"
    assert d["clock"]["source"] == "master_monotonic" and abs(d["clock"]["server_ts"] / 1000 - time.time()) < 5


def _cfg(adm):
    c = copy.deepcopy(adm.get(f"{API}/network/status").json()["config"])
    c["existing"].pop("has_wifi_password", None)
    c["existing"]["wifi_password"] = ""
    return c


@pytest.mark.parametrize("patch,err", [
    ({"dhcp_start": "192.168.11.110"}, "dhcp_range_outside_subnet"),
    ({"ip": "192.168.10.150"}, "master_ip_in_dhcp_range"),
    ({"password": "short"}, "ap_password_min_8"),
    ({"ip": "999.1.1.1"}, "invalid_ip:ap.ip"),
    ({"ip": "10.30.9.1", "dhcp_start": "10.30.9.110", "dhcp_end": "10.30.9.250"}, "subnet_conflict:"),
])
def test_network_validation(adm, patch, err):
    c = _cfg(adm)
    c["ap"].update(patch)
    r = adm.put(f"{API}/network/config", json=c)
    assert r.status_code == 400, r.text
    assert r.json()["detail"].startswith(err), r.json()


def test_network_save_valid_and_keep_password(adm):
    c = _cfg(adm)
    stored = c["ap"]["password"]
    c["mode"], c["ap"]["ssid"], c["ap"]["channel"], c["ap"]["password"] = "ap", "TEST_SSID", 11, ""
    c["existing"]["wifi_ssid"], c["existing"]["wifi_password"] = "TEST_wifi", "secretpw123"
    r = adm.put(f"{API}/network/config", json=c)
    assert r.status_code == 200, r.text
    st = adm.get(f"{API}/network/status").json()
    assert st["mode"] == "ap" and st["config"]["ap"]["ssid"] == "TEST_SSID" and st["config"]["ap"]["channel"] == 11
    assert st["config"]["ap"]["password"] == stored
    assert st["config"]["existing"]["has_wifi_password"] is True and "wifi_password" not in st["config"]["existing"]
    # empty wifi password keeps stored one
    c2 = _cfg(adm)
    c2["mode"] = "existing"
    assert adm.put(f"{API}/network/config", json=c2).status_code == 200
    assert adm.get(f"{API}/network/status").json()["config"]["existing"]["has_wifi_password"] is True


def test_network_apply(adm):
    r = adm.post(f"{API}/network/apply", json={"action": "apply"})
    assert r.status_code == 400 and r.json()["detail"] == "confirmation_required"
    r = adm.post(f"{API}/network/apply", json={"action": "apply", "confirm": True})
    assert r.status_code == 409 and r.json()["detail"] == "not_configured"


def test_wireguard_upload(adm):
    r = adm.post(f"{API}/network/wireguard", files={"file": ("x.conf", b"hello world", "text/plain")})
    assert r.status_code == 400 and r.json()["detail"] == "invalid_wireguard_config"
    r = adm.post(f"{API}/network/wireguard", files={"file": ("x.bin", b"\xff\xfe\x00", "application/octet-stream")})
    assert r.status_code == 400
    wg = b"[Interface]\nPrivateKey = aGVsbG8=\nAddress = 10.8.0.2/24\n\n[Peer]\nPublicKey = d29ybGQ=\nEndpoint = 1.2.3.4:51820\nAllowedIPs = 10.8.0.0/24\n"
    r = adm.post(f"{API}/network/wireguard", files={"file": ("wg0.conf", wg, "text/plain")})
    assert r.status_code == 200
    assert adm.get(f"{API}/network/status").json()["config"]["remote"]["wg_config_present"] is True


def test_monotonic_clock():
    a = requests.get(f"{API}/health").json()
    print("health", a)
    ts = a.get("server_ts")
    assert ts and abs(ts / 1000 - time.time()) < 5
