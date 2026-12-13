import asyncio
import base64
import hashlib
import json
import logging
import os
import secrets
import socket
import time
import uuid
from contextlib import suppress
from datetime import datetime, timezone
from pathlib import Path
from typing import List, Literal, Optional

from dotenv import load_dotenv
from fastapi import APIRouter, Depends, FastAPI, File, Header, HTTPException, Query, Request, UploadFile, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, PlainTextResponse, Response
from pydantic import BaseModel, Field
from starlette.middleware.cors import CORSMiddleware

import diagnostics as diag
from discovery import Discovery, local_ips
from streamdeck_service import StreamDeckService
from updates import UpdateError, Updates
from registry import DirectHub, Registry, build_router
from decks import NetDecks, build_deck_router
from satellite import SatelliteServer
from network import Network, NetworkIn, NetError, interfaces as net_interfaces
from types import SimpleNamespace

ROOT_DIR = Path(__file__).parent
load_dotenv(ROOT_DIR / ".env")

VERSION = "1.2.0"
HTTP_PORT = int(os.environ.get("PORT", "8001"))
DATA_DIR = Path(os.environ.get("DATA_DIR", str(ROOT_DIR.parent / "data")))  # outside the code tree
DATA_DIR.mkdir(parents=True, exist_ok=True)
if os.environ.get("STORAGE") == "file":
    from filestore import FileDB

    client = None
    db = FileDB(DATA_DIR / "talmtijd-data.json")
    STORAGE = "file"
else:
    from motor.motor_asyncio import AsyncIOMotorClient

    client = AsyncIOMotorClient(os.environ["MONGO_URL"])
    db = client[os.environ["DB_NAME"]]
    STORAGE = "mongodb"
UPLOAD_DIR = Path(os.environ.get("UPLOAD_DIR", str(ROOT_DIR / "uploads")))
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)

diag.setup_logging(Path(os.environ.get("LOG_DIR", str(ROOT_DIR / "logs"))))
logger = logging.getLogger("talmtijd")

app = FastAPI(
    title="Talmtijd API",
    version=VERSION,
    description="Countdown-timer voor atletiek technische nummers. Wijzigende commando's vereisen `Authorization: Bearer <token>` (via /api/auth/login) of `X-API-Key`.",
    docs_url="/api/docs",
    redoc_url="/api/redoc",
    openapi_url="/api/openapi.json",
)
api = APIRouter(prefix="/api")


_BOOT_WALL, _BOOT_MONO = time.time(), time.monotonic()


def now_ms() -> int:
    """Master reference clock: monotonic (immune to a wrong or jumping system date/NTP); clients sync to it by ping."""
    return int((_BOOT_WALL + time.monotonic() - _BOOT_MONO) * 1000)


def iso_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def hash_pin(pin: str, salt: str) -> str:
    return hashlib.pbkdf2_hmac("sha256", pin.encode(), salt.encode(), 100_000).hex()


# ---------------- Defaults ----------------
DEFAULT_PRESETS = [15, 30, 45, 60, 90, 120, 180, 240, 300]

PROFILE_DEFAULTS = {
    "bg_color": "#000000", "text_color": "#FFFFFF", "warn_color": "#FFD000", "end_color": "#FF2A2A",
    "warn_threshold_s": 15, "font_family": "Chivo", "font_weight": 900, "font_size_pct": 100,
    "align": "center", "margin_pct": 4, "show_title": False, "title_text": "", "show_event": False,
    "show_logo": False, "logo_url": "", "club_logo_url": "", "format": "mss", "orientation": "landscape",
    "blink_warning": False, "blink_end": False, "yellow_flag": False, "end_behavior": "hold",
    "end_text": "TIJD", "show_progress": False, "layout_mode": "auto", "layout": {},
    "transparent_bg": False, "text_shadow": False,
    "box_enabled": False, "box_color": "#0B1528", "box_opacity": 80, "box_radius": 12, "box_text_too": False, "box_border": "",
}

SEED_PROFILES = [
    {"id": "atleet", "name": "Atleet", "yellow_flag": True},
    {"id": "jury", "name": "Jury", "show_title": True, "title_text": "JURY", "show_event": True, "show_progress": True, "font_size_pct": 85},
    {"id": "publiek", "name": "Publiek", "show_event": True, "show_logo": True, "font_size_pct": 85},
    {"id": "compact", "name": "Compact", "format": "auto", "margin_pct": 2},
    {"id": "led", "name": "LED-bord", "margin_pct": 0, "font_size_pct": 110, "font_family": "IBM Plex Sans", "font_weight": 700},
    {"id": "staand", "name": "Staand", "orientation": "portrait", "show_event": True},
    {"id": "local", "name": "Lokaal Master-scherm", "show_event": True, "show_title": False},
    {"id": "livestream", "name": "Livestream", "transparent_bg": True, "text_shadow": True, "show_event": True, "show_progress": True,
     "layout_mode": "custom", "layout": {"time": {"x": 88, "y": 86, "size": 18}, "event": {"x": 88, "y": 75, "size": 3},
                                         "progress": {"x": 88, "y": 95, "size": 1, "width": 20}}},
]


def k(action="none", value=None, label="", icon="", bg="#0B1528", fg="#FFFFFF", long_action="none", long_value=None):
    return {"action": action, "value": value, "label": label, "icon": icon, "bg": bg, "fg": fg,
            "long_action": long_action, "long_value": long_value}


def sel(s):
    return k("select", s, f"{s // 60}:{s % 60:02d}" if s >= 60 else f"{s}s", "", "#132238")


def default_layouts():
    blank = k()
    return {
        "mini": {"brightness": 60, "long_press_ms": 600, "pages": [
            {"name": "Bediening", "keys": [k("toggle", None, "START", "play", "#FF5E1A"), k("reset", None, "RESET", "reset", long_action="restart"),
                                           k("timer_display"), sel(60), k("blackout_toggle", None, "ZWART", "blackout"), k("page_next", None, "MEER")]},
            {"name": "Tijden", "keys": [sel(30), sel(90), sel(120), k("adjust", -10, "-10", "minus"), k("adjust", 10, "+10", "plus"), k("page_prev", None, "TERUG")]},
        ]},
        "mk2": {"brightness": 60, "long_press_ms": 600, "pages": [
            {"name": "Bediening", "keys": [sel(30), sel(60), sel(90), sel(120), sel(180),
                                           k("toggle", None, "START", "play", "#FF5E1A"), k("pause", None, "PAUZE", "pause"), k("reset", None, "RESET", "reset"),
                                           k("restart", None, "HERSTART", "restart"), k("timer_display"),
                                           k("adjust", -10, "-10", "minus"), k("adjust", 10, "+10", "plus"), k("blackout_toggle", None, "ZWART", "blackout"),
                                           k("status_displays"), k("page_next", None, "MEER")]},
            {"name": "Meer", "keys": [sel(15), sel(45), sel(240), sel(300), blank,
                                      k("stop", None, "STOP", "stop"), k("resume", None, "VERDER", "play"), blank, blank, k("timer_display"),
                                      k("adjust", -1, "-1", "minus"), k("adjust", 1, "+1", "plus"), k("show", None, "TOON"), blank, k("page_prev", None, "TERUG")]},
        ]},
        "xl": {"brightness": 60, "long_press_ms": 600, "pages": [
            {"name": "Bediening", "keys": [sel(s) for s in (15, 30, 45, 60, 90, 120, 180, 300)] + [
                k("start", None, "START", "play", "#FF5E1A"), k("pause", None, "PAUZE", "pause"), k("resume", None, "VERDER", "play"),
                k("stop", None, "STOP", "stop"), k("reset", None, "RESET", "reset"), k("restart", None, "HERSTART", "restart"),
                k("timer_display"), k("status_displays"),
                k("adjust", -10, "-10", "minus"), k("adjust", -5, "-5", "minus"), k("adjust", -1, "-1", "minus"), k("adjust", 1, "+1", "plus"),
                k("adjust", 5, "+5", "plus"), k("adjust", 10, "+10", "plus"), k("blackout", None, "ZWART", "blackout"), k("show", None, "TOON")] +
                [blank] * 7 + [k("page_next", None, "MEER")]},
            {"name": "Meer", "keys": [sel(240)] + [blank] * 30 + [k("page_prev", None, "TERUG")]},
        ]},
    }


# ---------------- Models ----------------
class LoginIn(BaseModel):
    pin: str


class CommandIn(BaseModel):
    command: str = Field(description="start|pause|resume|toggle|stop|reset|restart|select|set|adjust|blackout|show|blackout_toggle|group_blackout|group_show|group_blackout_toggle|live_enter|live_exit|live_toggle")
    seconds: Optional[float] = None
    group_id: Optional[str] = Field(None, max_length=20, description="for group_blackout|group_show|group_blackout_toggle")


class SettingsIn(BaseModel):
    master_name: Optional[str] = None
    event_name: Optional[str] = None
    language: Optional[str] = None
    presets: Optional[List[int]] = None
    auto_start_on_select: Optional[bool] = None
    sync_loss_mode: Optional[str] = None
    sync_loss_grace_s: Optional[float] = None
    default_profile_id: Optional[str] = None
    auto_recover: Optional[bool] = None
    screen_persistence: Optional[str] = None
    local_profile_id: Optional[str] = Field(None, max_length=40)
    live_touch_exit: Optional[bool] = None
    live_autostart: Optional[bool] = None
    live_exit_key: Optional[str] = Field(None, max_length=20)
    live_hide_cursor: Optional[bool] = None
    live_screen: Optional[str] = Field(None, max_length=160)
    live_corner: Optional[Literal["off", "top-left", "top-right", "bottom-left", "bottom-right"]] = None


class PinChangeIn(BaseModel):
    current_pin: str
    new_pin: str = Field(min_length=4, max_length=12)


class ProfileIn(BaseModel):
    model_config = {"extra": "allow"}
    name: str


class DisplayPatch(BaseModel):
    name: Optional[str] = None
    profile_id: Optional[str] = None
    enabled: Optional[bool] = None
    blackout: Optional[bool] = None


class DisplayAction(BaseModel):
    action: str = Field(description="identify|refresh|restart|restart_kiosk|reboot")


class ApplyIn(BaseModel):
    version: str
    confirm: bool = False
    force: bool = False


class RollbackIn(BaseModel):
    backup_id: str
    confirm: bool = False
    force: bool = False


class LayoutsIn(BaseModel):
    layouts: dict


# ---------------- Timer ----------------
class Timer:
    def __init__(self):
        self.status = "stopped"
        self.duration_ms = 60_000
        self.rem = 60_000
        self.anchor = 0.0
        self.blackout = False
        self.seq = 0

    def remaining(self) -> int:
        if self.status == "running":
            return max(0, self.rem - int((time.monotonic() - self.anchor) * 1000))
        return self.rem

    def snapshot(self) -> dict:
        return {"status": self.status, "duration_ms": self.duration_ms, "remaining_ms": self.remaining(),
                "server_ts": now_ms(), "blackout": self.blackout, "seq": self.seq}

    def _run(self):
        self.anchor = time.monotonic()
        self.status = "running"

    def apply(self, cmd: str, seconds: Optional[float], auto_start: bool) -> None:
        if cmd in ("select", "set"):
            if seconds is None or seconds <= 0:
                raise HTTPException(400, "seconds > 0 required")
            self.duration_ms = int(seconds * 1000)
            self.rem, self.status = self.duration_ms, "stopped"
            if auto_start:
                self._run()
        elif cmd == "start":
            if self.status == "paused":
                self._run()
            elif self.status != "running":
                self.rem = self.duration_ms
                self._run()
        elif cmd == "pause":
            if self.status == "running":
                self.rem, self.status = self.remaining(), "paused"
        elif cmd == "resume":
            if self.status == "paused":
                self._run()
        elif cmd == "toggle":
            self.apply("pause" if self.status == "running" else "start", None, False)
        elif cmd == "stop":
            self.rem, self.status = self.remaining(), "stopped"
        elif cmd == "reset":
            self.rem, self.status = self.duration_ms, "stopped"
        elif cmd == "restart":
            self.rem = self.duration_ms
            self._run()
        elif cmd == "adjust":
            if not seconds:
                raise HTTPException(400, "seconds required")
            new = max(0, min(self.remaining() + int(seconds * 1000), 99 * 60_000))
            self.rem = new
            if self.status == "running":
                self.anchor = time.monotonic()
                if new == 0:
                    self.status = "finished"
            elif self.status == "finished" and new > 0:
                self.status = "paused"
        elif cmd == "blackout":
            self.blackout = True
        elif cmd == "show":
            self.blackout = False
        elif cmd == "blackout_toggle":
            self.blackout = not self.blackout
        else:
            raise HTTPException(400, f"unknown command {cmd}")
        self.seq += 1


timer = Timer()


# ---------------- Connections ----------------
class Hub:
    def __init__(self):
        self.displays: dict[str, WebSocket] = {}
        self.controls: set[WebSocket] = set()
        self.live: dict[str, dict] = {}  # display_id -> live metrics

    async def send(self, ws: WebSocket, msg: dict):
        with suppress(Exception):
            await ws.send_json(msg)

    async def broadcast_state(self):
        msg = {"type": "state", "state": timer.snapshot()}
        await asyncio.gather(*[self.send(ws, msg) for ws in list(self.controls)])
        await registry.relay(settings_cache["master_id"])
        if direct.conns:
            await direct.relay()
        uplink_event.set()

    async def broadcast_controls(self, msg: dict):
        await asyncio.gather(*[self.send(ws, msg) for ws in list(self.controls)])


hub = Hub()
uplink_event = asyncio.Event()
settings_cache: dict = {}
layouts_cache: dict = {}


async def get_settings() -> dict:
    return settings_cache


async def save_settings(update: dict):
    settings_cache.update(update)
    await db.settings.update_one({"id": "master"}, {"$set": update}, upsert=True)


async def ensure_seed():
    doc = await db.settings.find_one({"id": "master"}, {"_id": 0})
    if not doc:
        salt = secrets.token_hex(8)
        doc = {
            "id": "master", "master_id": "M-" + secrets.token_hex(3).upper(), "master_name": "Master 01",
            "event_name": "Verspringen", "language": "nl", "presets": DEFAULT_PRESETS, "auto_start_on_select": False,
            "sync_loss_mode": "hold", "sync_loss_grace_s": 5, "default_profile_id": "atleet",
            "pin_salt": salt, "pin_hash": hash_pin("1234", salt), "api_key": secrets.token_urlsafe(24),
            "duration_ms": 60_000, "created_at": iso_now(),
        }
        await db.settings.insert_one(dict(doc))
    for key, val in (("master_join_key", secrets.token_urlsafe(18)), ("screen_persistence", "remember")):
        if not doc.get(key):
            doc[key] = val
            await db.settings.update_one({"id": "master"}, {"$set": {key: val}})
    settings_cache.clear()
    settings_cache.update(doc)
    for p in SEED_PROFILES:
        if not await db.profiles.find_one({"id": p["id"]}):
            await db.profiles.insert_one({**PROFILE_DEFAULTS, **p, "created_at": iso_now()})
    lay = await db.streamdeck.find_one({"id": "layouts"}, {"_id": 0})
    if not lay:
        lay = {"id": "layouts", "layouts": default_layouts()}
        await db.streamdeck.insert_one(dict(lay))
    layouts_cache.clear()
    layouts_cache.update(lay["layouts"])
    # Safe state after (re)start: stopped at last selected duration
    timer.duration_ms = timer.rem = int(doc.get("duration_ms", 60_000))
    timer.status = "stopped"


def device_role() -> str:
    return settings_cache.get("device_role") or os.environ.get("DEFAULT_DEVICE_ROLE", "master")


def public_settings(s: dict) -> dict:
    out = {k: v for k, v in s.items() if k not in ("pin_hash", "pin_salt", "_id", "operator_pin_hash", "operator_salt")}
    out["operator_pin_enabled"] = bool(s.get("operator_pin_hash"))
    return out


# ---------------- Auth ----------------
async def require_auth(authorization: Optional[str] = Header(None), x_api_key: Optional[str] = Header(None)):
    if x_api_key and secrets.compare_digest(x_api_key, settings_cache.get("api_key", "")):
        return "api"
    if authorization and authorization.lower().startswith("bearer "):
        token = authorization[7:]
        sess = await db.sessions.find_one({"token": token})
        if sess:
            return f"session_{sess.get('role', 'admin')}"
    raise HTTPException(401, "Not authenticated")


async def require_admin(who=Depends(require_auth)):
    if who not in ("session_admin", "api"):
        raise HTTPException(403, "Administrator permission required")
    return who


async def token_valid(token: Optional[str]) -> bool:
    return bool(token) and bool(await db.sessions.find_one({"token": token}))


# ---------------- Command execution ----------------
async def execute_command(cmd: str, seconds, source: str = "api") -> dict:
    if cmd in ("live_enter", "live_exit", "live_toggle"):  # local Master screen only (admin window on this computer)
        await hub.broadcast_controls({"type": "local_live", "mode": cmd[5:], "source": source})
        logger.info("local LIVE %s from %s", cmd[5:], source)
        diag.record_command(cmd, None, source)
        return timer.snapshot()
    if cmd in ("group_blackout", "group_show", "group_blackout_toggle"):  # Stream Deck group keys (value = group id)
        gid = str(seconds or "")
        action = ("show" if registry.group_blackout.get(gid) else "blackout") if cmd == "group_blackout_toggle" else cmd[6:]
        res = await registry.group_action(gid, action)
        logger.info("group %s %s from %s (%d screens)", gid, action, source, res["done"])
        return timer.snapshot()
    timer.apply(cmd, float(seconds) if seconds not in (None, "") else None, settings_cache.get("auto_start_on_select", False))
    if cmd in ("select", "set"):
        await save_settings({"duration_ms": timer.duration_ms})
    logger.info("command %s %s from %s", cmd, seconds, source)
    diag.record_command(cmd, seconds, source)
    await hub.broadcast_state()
    return timer.snapshot()


def sd_notify(msg: str):
    """systemd watchdog ping (Type=notify, WatchdogSec)."""
    addr = os.environ.get("NOTIFY_SOCKET")
    if not addr:
        return
    if addr.startswith("@"):
        addr = "\0" + addr[1:]
    with suppress(OSError, AttributeError):
        s = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
        s.connect(addr)
        s.sendall(msg.encode())
        s.close()


async def display_watchdog():
    """Recover displays whose page stopped reporting or stopped rendering."""
    if not settings_cache.get("auto_recover", True):
        return
    now = time.time()
    for did, ws in list(hub.displays.items()):
        live = hub.live.setdefault(did, {})
        if now - live.get("_last_recovery", 0) < 30:
            continue
        silent = now - live.get("_last_status", now)
        lag = live.get("render_lag_ms") or 0
        if silent > 15:
            logger.warning("watchdog: display %s silent for %.0fs, forcing reconnect", did, silent)
            live.update(_last_recovery=now, recoveries=live.get("recoveries", 0) + 1, last_recovery=iso_now())
            with suppress(Exception):
                await ws.close()
        elif lag > 8000:
            logger.warning("watchdog: display %s render stalled (%d ms), reloading page", did, lag)
            live.update(_last_recovery=now, recoveries=live.get("recoveries", 0) + 1, last_recovery=iso_now())
            await hub.send(ws, {"type": "action", "action": "refresh"})


async def tick_loop():
    beat = 0
    while True:
        await asyncio.sleep(0.05)
        if timer.status == "running" and timer.remaining() <= 0:
            timer.rem, timer.status = 0, "finished"
            timer.seq += 1
            await hub.broadcast_state()
        beat += 1
        if beat % 20 == 0:  # heartbeat 1s
            await hub.broadcast_state()
        if beat % 100 == 0:
            sd_notify("WATCHDOG=1")
            await display_watchdog()
        if beat % 40 == 0 and hub.controls:
            await hub.broadcast_controls({"type": "displays", "displays": await list_displays_data()})
            await hub.broadcast_controls({"type": "streamdeck", "status": sd_status()})


# ---------------- Displays ----------------
async def list_displays_data() -> list:
    return await registry.list_screens()


async def _legacy_list_displays() -> list:
    docs = await db.displays.find({}, {"_id": 0}).sort("created_at", 1).to_list(500)
    for d in docs:
        d["online"] = d["id"] in hub.displays
        d.update({k: v for k, v in hub.live.get(d["id"], {}).items() if not k.startswith("_")})
    return docs


def display_counts():
    return registry.counts_for_local()


def _legacy_display_counts():
    return len(hub.displays), max(len(hub.displays), int(settings_cache.get("_display_total", 0)))


async def refresh_display_total():
    settings_cache["_display_total"] = await db.displays.count_documents({"enabled": True})


async def display_config(display_id: str) -> dict:
    d = await db.displays.find_one({"id": display_id}, {"_id": 0}) or {}
    pid = d.get("profile_id") or settings_cache.get("default_profile_id", "atleet")
    prof = await db.profiles.find_one({"id": pid}, {"_id": 0}) or await db.profiles.find_one({"id": "atleet"}, {"_id": 0}) or {}
    s = settings_cache
    return {"type": "config", "display": d, "profile": {**PROFILE_DEFAULTS, **prof},
            "master": {"master_id": s["master_id"], "master_name": s["master_name"], "event_name": s["event_name"],
                       "sync_loss_mode": s["sync_loss_mode"], "sync_loss_grace_s": s["sync_loss_grace_s"], "version": VERSION}}


async def push_config(display_id: Optional[str] = None):
    await registry.ensure_local_master()
    if display_id:
        await registry.push(display_id)
    else:
        await registry.push_all()


# ---------------- Routes ----------------
@api.get("/health", tags=["system"])
async def health():
    return {"ok": True, "version": VERSION, "server_ts": now_ms()}


@api.get("/info", tags=["system"], summary="Publieke Master-info (verbinding testen)")
async def info():
    s = settings_cache
    return {"app": "talmtijd", "master_id": s["master_id"], "master_name": s["master_name"],
            "event_name": s["event_name"], "language": s["language"], "version": VERSION, "server_ts": now_ms(),
            "device_role": device_role()}


class RoleIn(BaseModel):
    role: str = Field(pattern="^(master|client)$")


def is_local(request: Request) -> bool:
    host = request.client.host if request.client else ""
    return host in ("127.0.0.1", "::1", "localhost") and not request.headers.get("x-forwarded-for")


@api.post("/device/role", tags=["system"], summary="Rol van dit apparaat (alleen lokaal of met pincode)")
async def set_device_role(body: RoleIn, request: Request, authorization: Optional[str] = Header(None)):
    authed = authorization and authorization.lower().startswith("bearer ") and await token_valid(authorization[7:])
    if not (is_local(request) or authed):
        raise HTTPException(403, "Only from this device or with admin login")
    await save_settings({"device_role": body.role})
    logger.info("device role set to %s", body.role)
    return {"device_role": body.role}


def own_beacon():
    s = settings_cache
    if not s or device_role() != "master":
        return None
    return {"master_id": s["master_id"], "master_name": s["master_name"], "event_name": s["event_name"], "version": VERSION}


@api.get("/discovery/masters", tags=["discovery"], summary="Masters gevonden op het lokale netwerk")
async def discovered_masters(request: Request):
    peers = [p for p in (discovery.list() if discovery else []) if not p.get("self")]
    me = own_beacon()
    if me:
        proto = request.headers.get("x-forwarded-proto", request.url.scheme)
        host = request.headers.get("x-forwarded-host") or request.headers.get("host") or f"localhost:{HTTP_PORT}"
        alt = [f"http://{ip}:{HTTP_PORT}" for ip in local_ips()]
        peers.insert(0, {**me, "ip": host.split(":")[0], "url": f"{proto}://{host}", "alt_urls": alt, "self": True, "age_s": 0, "port": HTTP_PORT})
    ids = [p["master_id"] for p in peers]
    for p in peers:
        p["duplicate_id"] = ids.count(p["master_id"]) > 1
    return {"masters": peers, "this_device_role": device_role()}


@api.get("/diagnostics", tags=["diagnostics"], summary="Systeem- en schermgezondheid")
async def get_diagnostics(_=Depends(require_admin)):
    t0 = time.perf_counter()
    try:
        await db.command("ping")
        db_info = {"ok": True, "latency_ms": round((time.perf_counter() - t0) * 1000, 1), "backend": STORAGE}
    except Exception as exc:
        db_info = {"ok": False, "error": str(exc), "backend": STORAGE}
    displays = await list_displays_data()
    health = [{"id": d["id"], "name": d.get("name"), "online": d.get("online"), "ip": d.get("ip"), "latency_ms": d.get("latency_ms"),
               "sync_accuracy_ms": d.get("sync_accuracy_ms"), "last_contact": d.get("last_contact") or d.get("last_seen"),
               "uptime_s": d.get("uptime_s"), "agent": d.get("agent"), "temperature": d.get("temperature"), "render_lag_ms": d.get("render_lag_ms"), "recoveries": d.get("recoveries", 0), "last_recovery": d.get("last_recovery"), "issues": diag.display_issues(d)} for d in displays]
    online = [h for h in health if h["online"]]
    syncs = [h["sync_accuracy_ms"] for h in online if h["sync_accuracy_ms"] is not None]
    lats = [h["latency_ms"] for h in online if h["latency_ms"] is not None]
    return {
        "version": VERSION, "master_id": settings_cache.get("master_id"), "device_role": device_role(),
        "system": diag.system_info(str(DATA_DIR)), "database": db_info, "network": {"ips": local_ips(), "http_port": HTTP_PORT,
        "discovery_error": discovery.error if discovery else "not started", "peers": discovery.list() if discovery else []},
        "connections": {"displays": len(hub.displays), "controls": len(hub.controls)}, "streamdeck": sd_status(),
        "timer": timer.snapshot(),
        "displays": {"total": len(health), "online": len(online), "worst_sync_ms": max(syncs) if syncs else None,
                     "avg_latency_ms": round(sum(lats) / len(lats), 1) if lats else None,
                     "with_issues": sum(1 for h in health if h["issues"]), "items": health},
        "commands": list(diag.COMMANDS)[:50],
    }


@api.get("/diagnostics/logs", tags=["diagnostics"])
async def get_logs(level: str = "", q: str = "", limit: int = 300, _=Depends(require_admin)):
    order = ["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"]
    min_i = order.index(level.upper()) if level.upper() in order else 0
    rows = [r for r in diag.LOG_BUFFER if order.index(r["level"]) >= min_i and (not q or q.lower() in r["message"].lower())]
    return {"logs": rows[-min(limit, 1500):]}


@api.get("/diagnostics/logs/download", tags=["diagnostics"], response_class=PlainTextResponse)
async def download_logs(_=Depends(require_admin)):
    return "\n".join(f"{r['ts']} {r['level']:<8} {r['logger']}: {r['message']}" for r in diag.LOG_BUFFER)


login_fails = {"count": 0, "locked_until": 0.0}


@api.post("/auth/login", tags=["auth"])
async def login(body: LoginIn):
    s = settings_cache
    if time.time() < login_fails["locked_until"]:
        raise HTTPException(429, "Too many attempts")
    role = "admin"
    if not secrets.compare_digest(hash_pin(body.pin, s["pin_salt"]), s["pin_hash"]):
        role = "operator"
    if role == "operator" and not (s.get("operator_pin_hash") and secrets.compare_digest(hash_pin(body.pin, s.get("operator_salt", "")), s["operator_pin_hash"])):
        login_fails["count"] += 1
        if login_fails["count"] >= 5:
            login_fails.update(count=0, locked_until=time.time() + 30)
        raise HTTPException(401, "Invalid PIN")
    login_fails["count"] = 0
    token = secrets.token_urlsafe(32)
    await db.sessions.insert_one({"token": token, "role": role, "created_at": iso_now()})
    return {"token": token, "role": role}


@api.post("/auth/logout", tags=["auth"])
async def logout(authorization: Optional[str] = Header(None)):
    if authorization and authorization.lower().startswith("bearer "):
        await db.sessions.delete_one({"token": authorization[7:]})
    return {"ok": True}


@api.get("/auth/check", tags=["auth"])
async def auth_check(who=Depends(require_auth)):
    return {"ok": True, "role": "admin" if who in ("session_admin", "api") else "operator"}


@api.get("/state", tags=["timer"], summary="Huidige klokstatus")
async def get_state():
    return timer.snapshot()


@api.post("/timer/command", tags=["timer"], summary="Klokcommando uitvoeren")
async def timer_command(body: CommandIn, who=Depends(require_auth)):
    return await execute_command(body.command, body.group_id if body.command.startswith("group_") else body.seconds, "api" if who == "api" else f"console:{who[8:]}")



class LiveIn(BaseModel):
    mode: Literal["on", "off", "toggle"]


@api.post("/local-display/live", tags=["timer"], summary="Lokaal Master-scherm LIVE aan/uit (admin)")
async def local_display_live(body: LiveIn, who=Depends(require_admin)):
    await execute_command({"on": "live_enter", "off": "live_exit"}.get(body.mode, "live_toggle"), None, f"remote:{who}")
    return {"ok": True, "mode": body.mode}

@api.get("/settings", tags=["settings"])
async def read_settings(who=Depends(require_auth)):
    data = public_settings({k: v for k, v in settings_cache.items() if not k.startswith("_")})
    if who == "session_operator":
        data = {k: data.get(k) for k in ("master_id", "master_name", "event_name", "language", "presets", "default_profile_id", "auto_start_on_select")}
    return data


@api.put("/settings", tags=["settings"])
async def update_settings(body: SettingsIn, _=Depends(require_admin)):
    upd = body.model_dump(exclude_none=True)
    if "presets" in upd:
        upd["presets"] = [int(p) for p in upd["presets"] if int(p) > 0]
    if "screen_persistence" in upd and upd["screen_persistence"] not in ("remember", "pool", "manual", "reapprove"):
        raise HTTPException(400, "invalid screen_persistence")
    if "sync_loss_mode" in upd and upd["sync_loss_mode"] not in ("hold", "continue", "freeze", "warning", "black"):
        raise HTTPException(400, "invalid sync_loss_mode")
    await save_settings(upd)
    await push_config()
    return public_settings({k: v for k, v in settings_cache.items() if not k.startswith("_")})


@api.post("/settings/pin", tags=["settings"])
async def change_pin(body: PinChangeIn, _=Depends(require_admin), authorization: Optional[str] = Header(None)):
    s = settings_cache
    if not secrets.compare_digest(hash_pin(body.current_pin, s["pin_salt"]), s["pin_hash"]):
        raise HTTPException(400, "Current PIN incorrect")
    if not body.new_pin.isdigit():
        raise HTTPException(400, "PIN must be digits")
    salt = secrets.token_hex(8)
    await save_settings({"pin_salt": salt, "pin_hash": hash_pin(body.new_pin, salt)})
    current = authorization[7:] if authorization and authorization.lower().startswith("bearer ") else ""
    await db.sessions.delete_many({"token": {"$ne": current}})  # sign out other sessions
    return {"ok": True}


class OperatorPinIn(BaseModel):
    pin: str = Field("", max_length=12)


@api.post("/settings/operator-pin", tags=["settings"], summary="Pincode voor bedieners (alleen klok) instellen of wissen")
async def set_operator_pin(body: OperatorPinIn, _=Depends(require_admin)):
    if body.pin and (not body.pin.isdigit() or len(body.pin) < 4):
        raise HTTPException(400, "PIN must be at least 4 digits")
    if body.pin and secrets.compare_digest(hash_pin(body.pin, settings_cache["pin_salt"]), settings_cache["pin_hash"]):
        raise HTTPException(400, "Operator PIN must differ from admin PIN")
    salt = secrets.token_hex(8)
    await save_settings({"operator_salt": salt, "operator_pin_hash": hash_pin(body.pin, salt) if body.pin else ""})
    await db.sessions.delete_many({"role": "operator"})
    return {"ok": True, "enabled": bool(body.pin)}


@api.post("/settings/joinkey/regenerate", tags=["settings"])
async def regen_join_key(_=Depends(require_admin)):
    await save_settings({"master_join_key": secrets.token_urlsafe(18)})
    return {"master_join_key": settings_cache["master_join_key"]}


@api.post("/settings/apikey/regenerate", tags=["settings"])
async def regen_key(_=Depends(require_admin)):
    await save_settings({"api_key": secrets.token_urlsafe(24)})
    return {"api_key": settings_cache["api_key"]}


@api.get("/profiles", tags=["profiles"])
async def list_profiles(_=Depends(require_admin)):
    docs = await db.profiles.find({}, {"_id": 0}).sort("created_at", 1).to_list(200)
    return [{**PROFILE_DEFAULTS, **d} for d in docs]


@api.post("/profiles", tags=["profiles"])
async def create_profile(body: ProfileIn, _=Depends(require_admin)):
    doc = {**PROFILE_DEFAULTS, **body.model_dump(), "id": uuid.uuid4().hex[:10], "created_at": iso_now()}
    doc.pop("_id", None)
    await db.profiles.insert_one(dict(doc))
    doc.pop("_id", None)
    return doc


@api.put("/profiles/{pid}", tags=["profiles"])
async def update_profile(pid: str, body: ProfileIn, _=Depends(require_admin)):
    data = {k: v for k, v in body.model_dump().items() if k not in ("id", "_id", "created_at")}
    res = await db.profiles.update_one({"id": pid}, {"$set": data})
    if not res.matched_count:
        raise HTTPException(404, "Profile not found")
    for did in list(hub.displays):
        await push_config(did)
    return await db.profiles.find_one({"id": pid}, {"_id": 0})


@api.delete("/profiles/{pid}", tags=["profiles"])
async def delete_profile(pid: str, _=Depends(require_admin)):
    if pid == settings_cache.get("default_profile_id"):
        raise HTTPException(400, "Cannot delete default profile")
    if pid == "local":
        raise HTTPException(400, "The built-in local Master display profile cannot be deleted")
    await db.profiles.delete_one({"id": pid})
    await db.displays.update_many({"profile_id": pid}, {"$set": {"profile_id": None}})
    await push_config()
    return {"ok": True}


@api.get("/displays", tags=["displays"])
async def get_displays(_=Depends(require_admin)):
    return await list_displays_data()


@api.patch("/displays/{did}", tags=["displays"])
async def patch_display(did: str, body: DisplayPatch, _=Depends(require_admin)):
    upd = body.model_dump(exclude_unset=True)
    if upd.get("profile_id") and not await db.profiles.find_one({"id": upd["profile_id"]}):
        raise HTTPException(400, "Unknown profile")
    res = await db.displays.update_one({"id": did}, {"$set": upd})
    if not res.matched_count:
        raise HTTPException(404, "Display not found")
    await refresh_display_total()
    await push_config(did)
    return await db.displays.find_one({"id": did}, {"_id": 0})


@api.delete("/displays/{did}", tags=["displays"])
async def delete_display(did: str, _=Depends(require_admin)):
    await db.displays.delete_one({"id": did})
    hub.live.pop(did, None)
    ws = hub.displays.get(did)
    if ws:
        hub.displays.pop(did, None)
        await hub.send(ws, {"type": "removed"})
        with suppress(Exception):
            await ws.close()
    await refresh_display_total()
    return {"ok": True}


@api.post("/displays/{did}/action", tags=["displays"])
async def display_action(did: str, body: DisplayAction, _=Depends(require_admin)):
    if body.action not in ("identify", "refresh", "restart", "restart_kiosk", "reboot"):
        raise HTTPException(400, "invalid action")
    ws = hub.displays.get(did)
    if not ws:
        raise HTTPException(409, "Display offline")
    if body.action in ("restart_kiosk", "reboot") and not hub.live.get(did, {}).get("agent"):
        raise HTTPException(409, "No watchdog agent on this display")
    logger.info("display %s action %s", did, body.action)
    await hub.send(ws, {"type": "action", "action": body.action})
    return {"ok": True}


@api.post("/displays/identify-all", tags=["displays"])
async def identify_all(_=Depends(require_admin)):
    for ws in list(hub.displays.values()):
        await hub.send(ws, {"type": "action", "action": "identify"})
    return {"ok": True, "count": len(hub.displays)}


def sd_status():
    return sd.status() if sd else {"available": False, "error": "not started", "devices": []}


@api.get("/streamdeck/status", tags=["streamdeck"])
async def streamdeck_status(_=Depends(require_admin)):
    return sd_status()


class SatelliteIn(BaseModel):
    enabled: bool
    port: int = Field(16622, ge=1024, le=65535)


async def run_on_master(mid, action, value, source):
    """Command from a network Stream Deck: only ever executed on its assigned Master."""
    if mid == settings_cache["master_id"]:
        await execute_command(action, value, source)
        return
    ws = registry.master_ws.get(mid)
    if ws:
        await ws.send_json({"type": "command", "command": action, "value": value, "source": source})


satellite = None


async def start_satellite():
    global satellite
    if satellite:
        await satellite.stop()
        satellite = None
    if settings_cache.get("satellite_enabled"):
        satellite = SatelliteServer(netdecks, int(settings_cache.get("satellite_port") or 16622))
        try:
            await satellite.start()
        except OSError as exc:
            logger.error("Companion Satellite server could not start: %s", exc)
            satellite = None


@api.post("/streamdeck/scan", tags=["streamdeck"], summary="FIND STREAM DECKS: direct USB scan op deze computer + diagnose")
async def streamdeck_scan(_=Depends(require_admin)):
    if not sd:
        return {**sd_status(), "diagnosis": "service_not_running", "host": socket.gethostname(), "conflicts": []}
    return await asyncio.to_thread(sd.scan)


class IdentifyIn(BaseModel):
    serial: str = Field(max_length=64)


@api.post("/streamdeck/identify", tags=["streamdeck"])
async def streamdeck_identify(body: IdentifyIn, _=Depends(require_admin)):
    if not sd or body.serial not in sd.decks:
        raise HTTPException(404, "Stream Deck not connected")
    sd.identify[body.serial] = time.time() + 8
    sd.decks[body.serial]["cache"].clear()
    return {"ok": True}


@api.get("/streamdeck/satellite", tags=["streamdeck"])
async def satellite_status(_=Depends(require_admin)):
    return {"enabled": bool(settings_cache.get("satellite_enabled")), "port": int(settings_cache.get("satellite_port") or 16622),
            "running": satellite is not None, "tested_with_real_client": False}


@api.put("/streamdeck/satellite", tags=["streamdeck"], summary="Companion Satellite-server aan/uit (geen authenticatie, alleen lokaal netwerk)")
async def satellite_config(body: SatelliteIn, _=Depends(require_admin)):
    await save_settings({"satellite_enabled": body.enabled, "satellite_port": body.port})
    await start_satellite()
    return await satellite_status()


@api.get("/streamdeck/elgato-plugin", tags=["streamdeck"], summary="Officiële Elgato-plugin (.streamDeckPlugin) downloaden")
async def elgato_plugin(_=Depends(require_admin)):
    from make_elgato_plugin import build_plugin
    data = await asyncio.to_thread(build_plugin)
    return Response(content=data, media_type="application/octet-stream",
                    headers={"Content-Disposition": 'attachment; filename="be.atletiekevents.talmtijd.streamDeckPlugin"'})


@api.get("/streamdeck/layouts", tags=["streamdeck"])
async def get_layouts(_=Depends(require_admin)):
    return {"layouts": layouts_cache}


@api.put("/streamdeck/layouts", tags=["streamdeck"])
async def put_layouts(body: LayoutsIn, _=Depends(require_admin)):
    for model, lay in body.layouts.items():
        if model not in ("mini", "mk2", "xl") or not isinstance(lay.get("pages"), list):
            raise HTTPException(400, f"invalid layout {model}")
    layouts_cache.clear()
    layouts_cache.update(body.layouts)
    await db.streamdeck.update_one({"id": "layouts"}, {"$set": {"layouts": body.layouts}}, upsert=True)
    if sd:
        for e in sd.decks.values():
            e["cache"].clear()
    return {"layouts": layouts_cache}


@api.post("/streamdeck/layouts/reset", tags=["streamdeck"])
async def reset_layouts(_=Depends(require_admin)):
    return await put_layouts(LayoutsIn(layouts=default_layouts()))


@api.get("/backup", tags=["system"], summary="Back-up van alle instellingen")
async def backup(_=Depends(require_admin)):
    return {
        "app": "talmtijd", "version": VERSION, "exported_at": iso_now(),
        "settings": public_settings({k: v for k, v in settings_cache.items() if not k.startswith("_")}),
        "profiles": await db.profiles.find({}, {"_id": 0}).to_list(500),
        "displays": await db.displays.find({}, {"_id": 0}).to_list(500),
        "streamdeck_layouts": layouts_cache,
    }


@api.post("/restore", tags=["system"], summary="Instellingen herstellen uit back-up")
async def restore(data: dict, _=Depends(require_admin)):
    if data.get("app") != "talmtijd":
        raise HTTPException(400, "Not a Talmtijd backup")
    s = {k: v for k, v in (data.get("settings") or {}).items() if k in (
        "master_name", "event_name", "language", "presets", "auto_start_on_select", "sync_loss_mode", "sync_loss_grace_s", "default_profile_id")}
    await save_settings(s)
    if data.get("profiles"):
        await db.profiles.delete_many({})
        await db.profiles.insert_many([{k: v for k, v in p.items() if k != "_id"} for p in data["profiles"]])
    for d in data.get("displays") or []:
        await db.displays.update_one({"id": d["id"]}, {"$set": {k: d.get(k) for k in ("name", "profile_id", "enabled") if k in d}}, upsert=False)
    if data.get("streamdeck_layouts"):
        await put_layouts(LayoutsIn(layouts=data["streamdeck_layouts"]))
    await push_config()
    return {"ok": True}


@api.post("/files", tags=["files"], summary="Logo uploaden (lokaal opgeslagen)")
async def upload_file(file: UploadFile = File(...), _=Depends(require_admin)):
    ext = Path(file.filename or "").suffix.lower()
    if ext not in (".png", ".jpg", ".jpeg", ".svg", ".webp", ".ttf", ".otf", ".woff", ".woff2"):
        raise HTTPException(400, "Unsupported file type")
    data = await file.read()
    if len(data) > 5 * 1024 * 1024:
        raise HTTPException(400, "File too large (max 5 MB)")
    name = uuid.uuid4().hex[:12] + ext
    (UPLOAD_DIR / name).write_bytes(data)
    return {"url": f"/api/files/{name}", "name": name}


@api.get("/files/{name}", tags=["files"])
async def get_file(name: str):
    p = (UPLOAD_DIR / Path(name).name)
    if not p.exists():
        raise HTTPException(404, "Not found")
    return FileResponse(p)


updates = Updates(DATA_DIR, VERSION, HTTP_PORT)


def update_error(exc: UpdateError):
    return HTTPException(400, str(exc))


@api.get("/updates", tags=["updates"], summary="Updatestatus, klaarstaande pakketten en back-ups")
async def get_updates(_=Depends(require_admin)):
    ok, reason = updates.can_apply()
    return {"current_version": VERSION, "can_apply": ok, "reason": reason, "install_root": updates.root,
            "staged": updates.list_staged(), "backups": updates.list_backups(), "status": updates.status(), "history": updates.history()}


@api.post("/updates/upload", tags=["updates"], summary="Offline updatepakket (.zip / .tar.gz) uploaden en controleren")
async def upload_update(file: UploadFile = File(...), _=Depends(require_admin)):
    data = await file.read()
    if len(data) > 300 * 1024 * 1024:
        raise HTTPException(400, "package_too_large")
    try:
        m = updates.stage(file.filename or "", data)
    except UpdateError as exc:
        logger.warning("update package rejected: %s", exc)
        raise update_error(exc)
    except (OSError, ValueError, Exception) as exc:  # corrupt archive
        logger.warning("update package unreadable: %s", exc)
        raise HTTPException(400, "corrupt_package")
    logger.info("update package %s staged", m["version"])
    return m


@api.delete("/updates/staged/{version}", tags=["updates"])
async def delete_staged(version: str, _=Depends(require_admin)):
    try:
        updates.delete_staged(version)
    except UpdateError as exc:
        raise update_error(exc)
    return {"ok": True}


def _guard_apply(confirm: bool, force: bool):
    if not confirm:
        raise HTTPException(400, "confirmation_required")
    ok, reason = updates.can_apply()
    if not ok:
        raise HTTPException(409, reason)
    if timer.status == "running" and not force:
        raise HTTPException(409, "timer_running")


async def _snapshot_settings(dest: Path):
    (dest / "settings.json").write_text(json.dumps(await backup(None), ensure_ascii=False), "utf-8")


@api.post("/updates/apply", tags=["updates"], summary="Klaarstaand pakket installeren (met automatische rollback)")
async def apply_update(body: ApplyIn, _=Depends(require_admin)):
    _guard_apply(body.confirm, body.force)
    src = updates.staged / body.version
    if not (src / "manifest.json").exists():
        raise HTTPException(404, "package_not_found")
    dest = updates.new_backup_dir()
    await _snapshot_settings(dest)
    try:
        updates.spawn("apply", src, body.version, dest)
    except UpdateError as exc:
        raise update_error(exc)
    logger.warning("update to %s started (backup %s)", body.version, dest.name)
    return {"ok": True, "backup_id": dest.name}


@api.post("/updates/rollback", tags=["updates"], summary="Terugzetten naar een eerdere versie")
async def rollback_update(body: RollbackIn, _=Depends(require_admin)):
    _guard_apply(body.confirm, body.force)
    src = updates.backups / Path(body.backup_id).name
    if not (src / "backend").is_dir():
        raise HTTPException(404, "backup_not_found")
    target = json.loads((src / "manifest.json").read_text("utf-8"))["version"]
    dest = updates.new_backup_dir()
    await _snapshot_settings(dest)
    try:
        updates.spawn("rollback", src, target, dest)
    except UpdateError as exc:
        raise update_error(exc)
    logger.warning("rollback to %s started (backup %s)", target, dest.name)
    return {"ok": True, "backup_id": dest.name, "target_version": target}


@api.get("/updates/backups/{backup_id}/settings", tags=["updates"], summary="Instellingen-snapshot van een back-up downloaden")
async def backup_settings(backup_id: str, _=Depends(require_admin)):
    f = updates.backups / Path(backup_id).name / "settings.json"
    if not f.exists():
        raise HTTPException(404, "Not found")
    return FileResponse(f, filename=f"talmtijd-settings-{backup_id}.json")


# ---------------- Network (offline / local operation) ----------------
network = Network(DATA_DIR, os.environ.get("INSTALL_ROOT", ""))


def net_error(exc: NetError):
    return HTTPException(400, str(exc))


def site_urls(request: Request):
    port = os.environ.get("PUBLIC_HTTP_PORT", str(HTTP_PORT))
    suffix = "" if port == "80" else f":{port}"
    proto = request.headers.get("x-forwarded-proto", request.url.scheme)
    host = request.headers.get("x-forwarded-host") or request.headers.get("host") or f"localhost:{HTTP_PORT}"
    ips = [f"http://{ip}{suffix}" for ip in local_ips()]
    mdns = f"http://talmtijd.local{suffix}" if not os.environ.get("REGISTRY_URL") else None
    return {"current": f"{proto}://{host}", "by_ip": ips, "mdns": mdns}


@api.get("/network/status", tags=["network"], summary="Netwerkstatus (internet is informatief, nooit vereist)")
async def network_status(request: Request, _=Depends(require_admin)):
    cfg = network.load()
    screens = await registry.list_screens()
    online = [d for d in screens if d.get("online")]
    lats = [d["latency_ms"] for d in online if d.get("latency_ms") is not None]
    ok, reason = network.can_apply()
    reg_url = os.environ.get("REGISTRY_URL")
    return {
        "mode": cfg["mode"], "config": network.public(cfg), "interfaces": net_interfaces(), "ap_active": network.ap_active(),
        "internet": await network.internet(), "master_ips": local_ips(), "http_port": HTTP_PORT,
        "registry": {"self": not reg_url, "url": reg_url or None, "connected_masters": len(registry.master_ws)},
        "displays": {"online": len(online), "total": len(screens), "avg_latency_ms": round(sum(lats) / len(lats), 1) if lats else None,
                     "max_latency_ms": max(lats) if lats else None},
        "urls": site_urls(request), "can_apply": ok, "reason": reason, "last_apply": network.last_apply,
        "clock": {"source": "master_monotonic", "server_ts": now_ms(), "system_time": iso_now()},
    }


@api.put("/network/config", tags=["network"], summary="Netwerkmodus en instellingen opslaan (nog niet toepassen)")
async def network_config(body: NetworkIn, _=Depends(require_admin)):
    try:
        cfg = network.save(body)
    except NetError as exc:
        raise net_error(exc)
    logger.info("network config saved (mode %s)", cfg["mode"])
    return network.public(cfg)


@api.post("/network/wireguard", tags=["network"], summary="WireGuard-configuratie (.conf) uploaden")
async def network_wireguard(file: UploadFile = File(...), _=Depends(require_admin)):
    data = await file.read()
    if len(data) > 64 * 1024:
        raise HTTPException(400, "file_too_large")
    try:
        network.save_wireguard(data)
    except (NetError, UnicodeDecodeError) as exc:
        raise HTTPException(400, str(exc) if isinstance(exc, NetError) else "invalid_wireguard_config")
    logger.info("wireguard config uploaded")
    return {"ok": True}


class NetApplyIn(BaseModel):
    action: str = Field("apply", pattern="^(apply|ap-on|ap-off)$")
    confirm: bool = False


@api.post("/network/apply", tags=["network"], summary="Netwerkinstellingen toepassen (verbindingen kunnen kort wegvallen)")
async def network_apply(body: NetApplyIn, _=Depends(require_admin)):
    if not body.confirm:
        raise HTTPException(400, "confirmation_required")
    try:
        res = await asyncio.to_thread(network.apply, body.action)
    except NetError as exc:
        logger.warning("network %s failed: %s", body.action, exc)
        raise HTTPException(409 if str(exc) in ("not_configured", "no_networkmanager") else 400, str(exc))
    logger.warning("network %s applied", body.action)
    return res


# ---------------- WebSockets ----------------
@app.websocket("/api/ws/display")
async def ws_display(ws: WebSocket, display_id: str = Query(...)):
    await ws.accept()
    await ws.send_json({"type": "use_screen", "url": "/screen"})  # self-assignment replaced by the Display Registry
    await ws.close()


@app.websocket("/api/ws/control")
async def ws_control(ws: WebSocket, token: str = Query("")):
    await ws.accept()
    if not await token_valid(token):
        await ws.send_json({"type": "unauthorized"})
        await ws.close()
        return
    hub.controls.add(ws)
    await hub.send(ws, {"type": "state", "state": timer.snapshot()})
    await hub.send(ws, {"type": "displays", "displays": await list_displays_data()})
    await hub.send(ws, {"type": "streamdeck", "status": sd_status()})
    try:
        while True:
            msg = await ws.receive_json()
            if msg.get("type") == "ping":
                await ws.send_json({"type": "pong", "t0": msg.get("t0"), "ts": now_ms()})
    except (WebSocketDisconnect, Exception):
        pass
    finally:
        hub.controls.discard(ws)


registry = Registry(SimpleNamespace(db=db, settings=settings_cache, local_snapshot=timer.snapshot, iso_now=iso_now, now_ms=now_ms,
                                    version=VERSION, profile_defaults=PROFILE_DEFAULTS))
hub.displays, hub.live = registry.conns, registry.live  # watchdog + diagnostics operate on registry screens
direct = DirectHub(db, timer.snapshot, now_ms, os.environ.get("REGISTRY_JOIN_KEY", ""))


@app.websocket("/api/ws/direct")
async def ws_direct(ws: WebSocket, id: str = Query(...), rev: int = Query(...), key: str = Query("")):
    """Fallback countdown stream for registry-assigned screens while the registry is unreachable."""
    await direct.serve(ws, id[:64], rev, key, settings_cache["master_id"])


async def registry_uplink(url: str, key: str):
    """Satellite mode: register this Master with a central Display Registry and stream its timer state."""
    import websockets

    target = url.rstrip("/").replace("http", "ws", 1) + f"/api/ws/master?id={settings_cache['master_id']}&key={key}"
    while True:
        try:
            async with websockets.connect(target, ping_interval=10) as ws:
                s = settings_cache
                await ws.send(json.dumps({"type": "hello", "name": s["master_name"], "discipline": s["event_name"], "version": VERSION,
                                          "address": os.environ.get("PUBLIC_URL", "")}))
                logger.info("connected to registry %s", url)

                async def sender():
                    while True:
                        with suppress(asyncio.TimeoutError):
                            await asyncio.wait_for(uplink_event.wait(), 1.0)
                        uplink_event.clear()
                        await ws.send(json.dumps({"type": "state", "state": timer.snapshot(), "name": settings_cache["master_name"], "discipline": settings_cache["event_name"]}))

                stask = asyncio.create_task(sender())
                try:
                    async for raw in ws:
                        msg = json.loads(raw)
                        if msg.get("type") == "ping":
                            await ws.send(json.dumps({"type": "pong", "t0": msg.get("t0")}))
                        elif msg.get("type") == "command" and msg.get("command"):  # Stream Deck on another Hub, routed by the registry
                            await execute_command(str(msg["command"]), msg.get("value"), str(msg.get("source") or "registry")[:60])
                        elif msg.get("type") == "allow" and isinstance(msg.get("screens"), dict):
                            await direct.set_allow(msg["screens"])
                        elif msg.get("type") == "unauthorized":
                            logger.error("registry rejected this Master (join key / blocked)")
                finally:
                    stask.cancel()
        except Exception as exc:
            logger.warning("registry uplink lost: %s", exc)
        await asyncio.sleep(3)


app.include_router(api)
app.include_router(build_router(registry, require_admin, require_auth))
netdecks = NetDecks(db, registry, run_on_master, lambda: layouts_cache, display_counts, iso_now)
app.include_router(build_deck_router(netdecks, require_admin, lambda req: registry.rate_ok(req.client.host if req.client else "?")), prefix="/api")
app.add_middleware(CORSMiddleware, allow_credentials=True, allow_origins=os.environ.get("CORS_ORIGINS", "*").split(","),
                   allow_methods=["*"], allow_headers=["*"])

# On a Raspberry Pi / standalone install the backend also serves the built frontend.
STATIC_DIR = os.environ.get("STATIC_DIR")
if STATIC_DIR and Path(STATIC_DIR).is_dir():
    from fastapi.staticfiles import StaticFiles

    @app.get("/{path:path}", include_in_schema=False)
    async def spa(path: str):
        root = Path(STATIC_DIR).resolve()
        f = (root / path).resolve()
        if path and f.is_file() and root in f.parents:
            return FileResponse(f)
        if not (root / "index.html").is_file():
            return PlainTextResponse("Talmtijd frontend not found (index.html missing in STATIC_DIR)", status_code=404)
        return FileResponse(root / "index.html")

sd: Optional[StreamDeckService] = None
discovery: Optional[Discovery] = None


@app.on_event("startup")
async def startup():
    global sd, discovery
    await db.sessions.create_index("token")
    await db.displays.create_index("id", unique=True)
    await db.profiles.create_index("id", unique=True)
    await ensure_seed()
    await refresh_display_total()
    app.state.tick = asyncio.create_task(tick_loop())
    sd_notify("READY=1")
    await registry.ensure_local_master()
    await registry.refresh_counts()
    await registry.refresh_group_state()
    network.ensure_default()
    await direct.load()
    await netdecks.load()
    app.state.decks = asyncio.create_task(netdecks.tick())
    await start_satellite()
    if os.environ.get("REGISTRY_URL") and os.environ.get("REGISTRY_JOIN_KEY"):
        app.state.uplink = asyncio.create_task(registry_uplink(os.environ["REGISTRY_URL"], os.environ["REGISTRY_JOIN_KEY"]))
    if os.environ.get("STREAMDECK_ENABLED", "1") == "1":
        sd = StreamDeckService(asyncio.get_running_loop(), lambda: {**timer.snapshot(), "group_blackout": dict(registry.group_blackout)},
                               lambda: layouts_cache, display_counts, execute_command, host=socket.gethostname())
        sd.start()
    if os.environ.get("DISCOVERY_ENABLED", "1") == "1":
        discovery = Discovery(own_beacon, HTTP_PORT)
        await discovery.start()
    logger.info("Talmtijd %s started (storage=%s, role=%s, master_id=%s)", VERSION, STORAGE, device_role(), settings_cache.get("master_id"))


@app.on_event("shutdown")
async def shutdown():
    app.state.tick.cancel()
    if sd:
        sd.stop()
    if discovery:
        discovery.stop()
    if client:
        client.close()
