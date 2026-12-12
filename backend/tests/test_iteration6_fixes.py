# Talmtijd iteration 6: retest of the network wifi password keep/clear (FIX 2) and the network API restore
import copy
import os
import shutil
from pathlib import Path

import pytest
import requests

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL").rstrip("/")
API = f"{BASE_URL}/api"
NET_FILE = Path("/app/data/network.json")
BACKUP = Path("/tmp/network.json.iter6.bak")


@pytest.fixture(scope="module")
def adm():
    r = requests.post(f"{API}/auth/login", json={"pin": "1234"})
    if r.status_code != 200:
        pytest.skip("admin login failed")
    se = requests.Session()
    se.headers.update({"Authorization": f"Bearer {r.json()['token']}"})
    shutil.copy2(NET_FILE, BACKUP)
    yield se
    shutil.copy2(BACKUP, NET_FILE)
    os.chmod(NET_FILE, 0o600)


def _cfg(adm):
    c = copy.deepcopy(adm.get(f"{API}/network/status").json()["config"])
    c["existing"].pop("has_wifi_password", None)
    c["existing"]["wifi_password"] = ""
    c["remote"] = {"wg_enabled": c["remote"].get("wg_enabled", False)}
    return c


def _has_pw(adm):
    return adm.get(f"{API}/network/status").json()["config"]["existing"]["has_wifi_password"]


def _put(adm, c):
    r = adm.put(f"{API}/network/config", json=c)
    assert r.status_code == 200, r.text


def _seed_pw(adm, ssid="TEST_wifiA"):
    c = _cfg(adm)
    c["mode"] = "existing"
    c["existing"]["wifi_ssid"], c["existing"]["wifi_password"] = ssid, "secretpw123"
    _put(adm, c)
    assert _has_pw(adm) is True


# Same SSID + empty password keeps the stored one
def test_same_ssid_keeps_password(adm):
    _seed_pw(adm)
    c = _cfg(adm)
    assert c["existing"]["wifi_ssid"] == "TEST_wifiA"
    _put(adm, c)
    assert _has_pw(adm) is True
    assert "wifi_password" not in adm.get(f"{API}/network/status").json()["config"]["existing"]


# Changed SSID + empty password clears it
def test_changed_ssid_clears_password(adm):
    _seed_pw(adm)
    c = _cfg(adm)
    c["existing"]["wifi_ssid"] = "TEST_wifiB"
    _put(adm, c)
    st = adm.get(f"{API}/network/status").json()["config"]["existing"]
    assert st["wifi_ssid"] == "TEST_wifiB" and st["has_wifi_password"] is False


# Empty SSID + empty password clears it
def test_empty_ssid_clears_password(adm):
    _seed_pw(adm)
    c = _cfg(adm)
    c["existing"]["wifi_ssid"] = ""
    _put(adm, c)
    assert _has_pw(adm) is False


# New SSID + new password stores the new password
def test_changed_ssid_with_password_stores(adm):
    _seed_pw(adm)
    c = _cfg(adm)
    c["existing"]["wifi_ssid"], c["existing"]["wifi_password"] = "TEST_wifiC", "otherpw999"
    _put(adm, c)
    assert _has_pw(adm) is True
    raw = NET_FILE.read_text()
    assert "otherpw999" in raw and "secretpw123" not in raw
