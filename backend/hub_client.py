"""Talmtijd Stream Deck Hub: drives Stream Decks connected by USB to THIS computer for a Master elsewhere on the network.

The Hub only talks USB/HID + one authenticated WebSocket to the Registry. It has no countdown engine: the Registry
sends the key visuals (derived from the assigned Master) and receives raw key presses. Fully offline, no cloud.
Run: Talmtijd --hub --registry http://192.168.10.100 [--hub-name "Hub PCO"]
"""
import asyncio
import itertools
import json
import logging
import os
import socket
import time
import urllib.request
import uuid as uuidlib
from pathlib import Path

import websockets

from streamdeck_service import StreamDeckService

logger = logging.getLogger("talmtijd.hub")
VERSION = "1.0.0"


def offline_keys(n, title, sub):
    keys = [["", "#000000", "#FFFFFF", None] for _ in range(n)]
    keys[0] = [title, "#7F1D1D", "#FFFFFF", None]
    if n > 1:
        keys[1] = [sub, "#000000", "#8A94A6", None]
    return keys


class Hub:
    def __init__(self, cfg_path: Path, registry: str = "", name: str = ""):
        self.cfg_path = cfg_path
        self.cfg = json.loads(cfg_path.read_text("utf-8")) if cfg_path.exists() else {}
        self.cfg.setdefault("uuid", str(uuidlib.uuid4()))
        if registry:
            self.cfg["registry"] = registry.rstrip("/")
        if name:
            self.cfg["name"] = name
        self.cfg.setdefault("name", f"Hub {socket.gethostname()}"[:40])
        self.save()
        self.visuals, self.connected, self.state = {}, False, "starting"
        self.session, self.seq = uuidlib.uuid4().hex[:12], itertools.count(1)
        self.latency_ms, self.last_msg = None, 0.0
        self.ws, self.loop, self.sd = None, None, None
        self.decks_changed = None

    def save(self):
        self.cfg_path.parent.mkdir(parents=True, exist_ok=True)
        self.cfg_path.write_text(json.dumps(self.cfg, indent=2), "utf-8")
        os.chmod(self.cfg_path, 0o600)

    def status(self):
        return {"hub": self.cfg["name"], "uuid": self.cfg["uuid"], "registry": self.cfg.get("registry"), "state": self.state,
                "connected": self.connected, "latency_ms": self.latency_ms, "usb": self.sd.status() if self.sd else None}

    # ---------- USB side (thread) ----------
    def visuals_for(self, serial):
        n = self.sd.decks[serial]["deck"].key_count() if serial in self.sd.decks else 15
        if not self.connected:
            return offline_keys(n, "OFFLINE", "Registry")
        return self.visuals.get(serial) or offline_keys(n, "WACHT", "Registry")

    def on_key(self, serial, idx, pressed):
        if not self.connected or not self.ws:  # never queue: no outdated START/RESET after a reconnect
            return
        msg = {"type": "key", "deck": serial, "key": idx, "pressed": pressed, "session": self.session, "seq": next(self.seq)}
        asyncio.run_coroutine_threadsafe(self.ws.send(json.dumps(msg)), self.loop)

    # ---------- network side ----------
    def announce(self):
        body = json.dumps({"uuid": self.cfg["uuid"], "name": self.cfg["name"], "version": VERSION, "host": socket.gethostname()}).encode()
        req = urllib.request.Request(self.cfg["registry"] + "/api/hubs/announce", data=body, headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=5) as r:
            self.cfg["token"] = json.loads(r.read())["token"]
        self.save()
        logger.info("hub registered at %s - approve its Stream Decks in Talmtijd > Stream Deck", self.cfg["registry"])

    def deck_list(self):
        return [{"serial": d["serial"], "keys": d["keys"], "deck_type": d["deck_type"], "firmware": d.get("firmware"),
                 "vendor_id": d.get("vendor_id"), "product_id": d.get("product_id")} for d in self.sd.status()["devices"]]

    async def session_loop(self):
        url = self.cfg["registry"].replace("http", "ws", 1) + f"/api/ws/hub?id={self.cfg['uuid']}&token={self.cfg['token']}"
        async with websockets.connect(url, open_timeout=5, ping_interval=None, max_size=2 ** 20) as ws:
            self.ws = ws
            first = json.loads(await asyncio.wait_for(ws.recv(), 5))
            if first.get("type") == "unauthorized":
                self.state = "auth_failed"
                raise PermissionError("authentication failed (hub removed or token invalid)")
            self.connected, self.state, self.last_msg = True, "connected", time.time()
            await ws.send(json.dumps({"type": "decks", "decks": self.deck_list(), "host": socket.gethostname()}))

            async def heartbeat():
                while True:
                    await asyncio.sleep(2)
                    await ws.send(json.dumps({"type": "ping", "t0": time.time() * 1000}))
                    if self.latency_ms is not None:
                        await ws.send(json.dumps({"type": "latency", "ms": self.latency_ms}))
                    if time.time() - self.last_msg > 6:
                        raise ConnectionError("heartbeat timeout")

            async def decks_watch():
                while True:
                    await self.decks_changed.wait()
                    self.decks_changed.clear()
                    await ws.send(json.dumps({"type": "decks", "decks": self.deck_list(), "host": socket.gethostname()}))

            tasks = [asyncio.create_task(heartbeat()), asyncio.create_task(decks_watch())]
            try:
                async for raw in ws:
                    m = json.loads(raw)
                    self.last_msg = time.time()
                    if m.get("type") == "visuals":
                        self.visuals[m["deck"]] = m["keys"]
                    elif m.get("type") == "pong":
                        self.latency_ms = round(time.time() * 1000 - float(m.get("t0") or 0), 1)
                    elif m.get("type") == "ack" and not m.get("ok"):
                        logger.info("key refused by registry: %s", m.get("error"))
                    for t in tasks:
                        if t.done():
                            t.result()
            finally:
                for t in tasks:
                    t.cancel()

    async def run(self):
        self.loop = asyncio.get_running_loop()
        self.decks_changed = asyncio.Event()
        self.sd = StreamDeckService(self.loop, None, lambda: {}, None, None, visuals_for=self.visuals_for, on_key_event=self.on_key,
                                    on_devices=lambda: self.loop.call_soon_threadsafe(self.decks_changed.set), host=socket.gethostname())
        self.sd.start()
        status_file = self.cfg_path.with_name("hub-status.json")
        backoff = 1
        while True:
            try:
                if not self.cfg.get("registry"):
                    self.state = "no_registry_configured"
                elif not self.cfg.get("token"):
                    await asyncio.to_thread(self.announce)
                    continue
                else:
                    await self.session_loop()
                    backoff = 1
            except PermissionError as exc:
                logger.error("%s", exc)
                self.cfg.pop("token", None) if os.environ.get("TALMTIJD_HUB_REREGISTER") else None
            except Exception as exc:  # noqa: BLE001 - registry unreachable / dropped: reconnect
                self.state = "registry_unreachable"
                logger.warning("registry %s unreachable: %s", self.cfg.get("registry"), exc)
            self.connected, self.ws = False, None
            status_file.write_text(json.dumps(self.status(), indent=2, default=str), "utf-8")
            await asyncio.sleep(backoff)
            backoff = min(backoff * 2, 10)
