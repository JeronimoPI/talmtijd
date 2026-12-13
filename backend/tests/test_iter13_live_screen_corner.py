# Talmtijd iteration 13: settings live_screen (monitor picker) + live_corner (LIVE badge) validation/persistence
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
    orig = se.get(f"{API}/settings").json()
    yield se
    se.put(f"{API}/settings", json={"live_screen": orig.get("live_screen") or "", "live_corner": orig.get("live_corner") or "off"})


# Valid corners persist
@pytest.mark.parametrize("corner", ["off", "top-left", "top-right", "bottom-left", "bottom-right"])
def test_corner_valid(s, corner):
    r = s.put(f"{API}/settings", json={"live_corner": corner})
    assert r.status_code == 200, r.text
    assert r.json()["live_corner"] == corner
    assert s.get(f"{API}/settings").json()["live_corner"] == corner


# Invalid corner -> 422
def test_corner_invalid(s):
    assert s.put(f"{API}/settings", json={"live_corner": "middle"}).status_code == 422


# live_screen persist, clear, max length
def test_screen_persist_and_clear(s):
    key = "TEST_Monitor · 1920×1080 @ 1920,0"
    r = s.put(f"{API}/settings", json={"live_screen": key})
    assert r.status_code == 200 and r.json()["live_screen"] == key
    assert s.get(f"{API}/settings").json()["live_screen"] == key
    r = s.put(f"{API}/settings", json={"live_screen": ""})
    assert r.status_code == 200 and r.json()["live_screen"] == ""


def test_screen_too_long(s):
    assert s.put(f"{API}/settings", json={"live_screen": "x" * 161}).status_code == 422
    assert s.put(f"{API}/settings", json={"live_screen": "x" * 160}).status_code == 200


# Auth required
def test_settings_put_requires_auth():
    assert requests.put(f"{API}/settings", json={"live_corner": "off"}).status_code == 401
