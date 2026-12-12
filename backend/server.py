import asyncio
import base64
import hashlib
import logging
import os
import secrets
import time
import uuid
from contextlib import suppress
from datetime import datetime, timezone
from pathlib import Path
from typing import List, Optional

from dotenv import load_dotenv
from fastapi import APIRouter, Depends, FastAPI, File, Header, HTTPException, Query, Request, UploadFile, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, PlainTextResponse
from pydantic import BaseModel, Field
from starlette.middleware.cors import CORSMiddleware

import diagnostics as diag
from discovery import Discovery, local_ips
from streamdeck_service import StreamDeckService

ROOT_DIR = Path(__file__).parent
load_dotenv(ROOT_DIR / ".env")

VERSION = "1.1.0"
HTTP_PORT = int(os.environ.get("PORT", "8001"))
DATA_DIR = Path(os.environ.get("DATA_DIR", str(ROOT_DIR)))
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


def now_ms() -> int:
    return int(time.time() * 1000)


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
    "end_text": "TIJD", "show_progress": False,
}

SEED_PROFILES = [
    {"id": "atleet", "name": "Atleet", "yellow_flag": True},
    {"id": "jury", "name": "Jury", "show_title": True, "title_text": "JURY", "show_event": True, "show_progress": True, "font_size_pct": 85},
    {"id": "publiek", "name": "Publiek", "show_event": True, "show_logo": True, "font_size_pct": 85},
    {"id": "compact", "name": "Compact", "format": "auto", "margin_pct": 2},
    {"id": "led", "name": "LED-bord", "margin_pct": 0, "font_size_pct": 110, "font_family": "IBM Plex Sans", "font_weight": 700},
    {"id": "staand", "name": "Staand", "orientation": "portrait", "show_event": True},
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
    command: str = Field(description="start|pause|resume|toggle|stop|reset|restart|select|set|adjust|blackout|show|blackout_toggle")
    seconds: Optional[float] = None


class SettingsIn(BaseModel):
    master_name: Optional[str] = None
    event_name: Optional[str] = None
    language: Optional[str] = None
    presets: Optional[List[int]] = None
    auto_start_on_select: Optional[bool] = None
    sync_loss_mode: Optional[str] = None
    sync_loss_grace_s: Optional[float] = None
    default_profile_id: Optional[str] = None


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
    action: str = Field(description="identify|refresh|restart")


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
        await asyncio.gather(*[self.send(ws, msg) for ws in list(self.displays.values()) + list(self.controls)])

    async def broadcast_controls(self, msg: dict):
        await asyncio.gather(*[self.send(ws, msg) for ws in list(self.controls)])


hub = Hub()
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


def public_settings(s: dict) -> dict:
    return {k: v for k, v in s.items() if k not in ("pin_hash", "pin_salt", "_id")}


# ---------------- Auth ----------------
async def require_auth(authorization: Optional[str] = Header(None), x_api_key: Optional[str] = Header(None)):
    if x_api_key and secrets.compare_digest(x_api_key, settings_cache.get("api_key", "")):
        return "api"
    if authorization and authorization.lower().startswith("bearer "):
        token = authorization[7:]
        if await db.sessions.find_one({"token": token}):
            return "session"
    raise HTTPException(401, "Not authenticated")


async def token_valid(token: Optional[str]) -> bool:
    return bool(token) and bool(await db.sessions.find_one({"token": token}))


# ---------------- Command execution ----------------
async def execute_command(cmd: str, seconds, source: str = "api") -> dict:
    timer.apply(cmd, float(seconds) if seconds not in (None, "") else None, settings_cache.get("auto_start_on_select", False))
    if cmd in ("select", "set"):
        await save_settings({"duration_ms": timer.duration_ms})
    logger.info("command %s %s from %s", cmd, seconds, source)
    diag.record_command(cmd, seconds, source)
    await hub.broadcast_state()
    return timer.snapshot()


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
        if beat % 40 == 0 and hub.controls:
            await hub.broadcast_controls({"type": "displays", "displays": await list_displays_data()})
            await hub.broadcast_controls({"type": "streamdeck", "status": sd_status()})


# ---------------- Displays ----------------
async def list_displays_data() -> list:
    docs = await db.displays.find({}, {"_id": 0}).sort("created_at", 1).to_list(500)
    for d in docs:
        d["online"] = d["id"] in hub.displays
        d.update(hub.live.get(d["id"], {}))
    return docs


def display_counts():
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
    ids = [display_id] if display_id else list(hub.displays)
    for i in ids:
        ws = hub.displays.get(i)
        if ws:
            await hub.send(ws, await display_config(i))


# ---------------- Routes ----------------
@api.get("/health", tags=["system"])
async def health():
    return {"ok": True, "version": VERSION, "server_ts": now_ms()}


@api.get("/info", tags=["system"], summary="Publieke Master-info (verbinding testen)")
async def info():
    s = settings_cache
    return {"app": "talmtijd", "master_id": s["master_id"], "master_name": s["master_name"],
            "event_name": s["event_name"], "language": s["language"], "version": VERSION, "server_ts": now_ms(),
            "device_role": s.get("device_role", "master")}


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
    if not s or s.get("device_role", os.environ.get("DEFAULT_DEVICE_ROLE", "master")) != "master":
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
    return {"masters": peers, "this_device_role": settings_cache.get("device_role", "master")}


@api.get("/diagnostics", tags=["diagnostics"], summary="Systeem- en schermgezondheid")
async def get_diagnostics(_=Depends(require_auth)):
    t0 = time.perf_counter()
    try:
        await db.command("ping")
        db_info = {"ok": True, "latency_ms": round((time.perf_counter() - t0) * 1000, 1), "backend": STORAGE}
    except Exception as exc:
        db_info = {"ok": False, "error": str(exc), "backend": STORAGE}
    displays = await list_displays_data()
    health = [{"id": d["id"], "name": d.get("name"), "online": d.get("online"), "ip": d.get("ip"), "latency_ms": d.get("latency_ms"),
               "sync_accuracy_ms": d.get("sync_accuracy_ms"), "last_contact": d.get("last_contact") or d.get("last_seen"),
               "uptime_s": d.get("uptime_s"), "issues": diag.display_issues(d)} for d in displays]
    online = [h for h in health if h["online"]]
    syncs = [h["sync_accuracy_ms"] for h in online if h["sync_accuracy_ms"] is not None]
    lats = [h["latency_ms"] for h in online if h["latency_ms"] is not None]
    return {
        "version": VERSION, "master_id": settings_cache.get("master_id"), "device_role": settings_cache.get("device_role", "master"),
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
async def get_logs(level: str = "", q: str = "", limit: int = 300, _=Depends(require_auth)):
    order = ["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"]
    min_i = order.index(level.upper()) if level.upper() in order else 0
    rows = [r for r in diag.LOG_BUFFER if order.index(r["level"]) >= min_i and (not q or q.lower() in r["message"].lower())]
    return {"logs": rows[-min(limit, 1500):]}


@api.get("/diagnostics/logs/download", tags=["diagnostics"], response_class=PlainTextResponse)
async def download_logs(_=Depends(require_auth)):
    return "\n".join(f"{r['ts']} {r['level']:<8} {r['logger']}: {r['message']}" for r in diag.LOG_BUFFER)


login_fails = {"count": 0, "locked_until": 0.0}


@api.post("/auth/login", tags=["auth"])
async def login(body: LoginIn):
    s = settings_cache
    if time.time() < login_fails["locked_until"]:
        raise HTTPException(429, "Too many attempts")
    if not secrets.compare_digest(hash_pin(body.pin, s["pin_salt"]), s["pin_hash"]):
        login_fails["count"] += 1
        if login_fails["count"] >= 5:
            login_fails.update(count=0, locked_until=time.time() + 30)
        raise HTTPException(401, "Invalid PIN")
    login_fails["count"] = 0
    token = secrets.token_urlsafe(32)
    await db.sessions.insert_one({"token": token, "created_at": iso_now()})
    return {"token": token}


@api.post("/auth/logout", tags=["auth"])
async def logout(authorization: Optional[str] = Header(None)):
    if authorization and authorization.lower().startswith("bearer "):
        await db.sessions.delete_one({"token": authorization[7:]})
    return {"ok": True}


@api.get("/auth/check", tags=["auth"])
async def auth_check(_=Depends(require_auth)):
    return {"ok": True}


@api.get("/state", tags=["timer"], summary="Huidige klokstatus")
async def get_state():
    return timer.snapshot()


@api.post("/timer/command", tags=["timer"], summary="Klokcommando uitvoeren")
async def timer_command(body: CommandIn, who=Depends(require_auth)):
    return await execute_command(body.command, body.seconds, "console" if who == "session" else "api")


@api.get("/settings", tags=["settings"])
async def read_settings(_=Depends(require_auth)):
    return public_settings({k: v for k, v in settings_cache.items() if not k.startswith("_")})


@api.put("/settings", tags=["settings"])
async def update_settings(body: SettingsIn, _=Depends(require_auth)):
    upd = body.model_dump(exclude_none=True)
    if "presets" in upd:
        upd["presets"] = [int(p) for p in upd["presets"] if int(p) > 0]
    if "sync_loss_mode" in upd and upd["sync_loss_mode"] not in ("hold", "continue", "freeze", "warning", "black"):
        raise HTTPException(400, "invalid sync_loss_mode")
    await save_settings(upd)
    await push_config()
    return public_settings({k: v for k, v in settings_cache.items() if not k.startswith("_")})


@api.post("/settings/pin", tags=["settings"])
async def change_pin(body: PinChangeIn, _=Depends(require_auth), authorization: Optional[str] = Header(None)):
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


@api.post("/settings/apikey/regenerate", tags=["settings"])
async def regen_key(_=Depends(require_auth)):
    await save_settings({"api_key": secrets.token_urlsafe(24)})
    return {"api_key": settings_cache["api_key"]}


@api.get("/profiles", tags=["profiles"])
async def list_profiles(_=Depends(require_auth)):
    docs = await db.profiles.find({}, {"_id": 0}).sort("created_at", 1).to_list(200)
    return [{**PROFILE_DEFAULTS, **d} for d in docs]


@api.post("/profiles", tags=["profiles"])
async def create_profile(body: ProfileIn, _=Depends(require_auth)):
    doc = {**PROFILE_DEFAULTS, **body.model_dump(), "id": uuid.uuid4().hex[:10], "created_at": iso_now()}
    doc.pop("_id", None)
    await db.profiles.insert_one(dict(doc))
    doc.pop("_id", None)
    return doc


@api.put("/profiles/{pid}", tags=["profiles"])
async def update_profile(pid: str, body: ProfileIn, _=Depends(require_auth)):
    data = {k: v for k, v in body.model_dump().items() if k not in ("id", "_id", "created_at")}
    res = await db.profiles.update_one({"id": pid}, {"$set": data})
    if not res.matched_count:
        raise HTTPException(404, "Profile not found")
    for did in list(hub.displays):
        await push_config(did)
    return await db.profiles.find_one({"id": pid}, {"_id": 0})


@api.delete("/profiles/{pid}", tags=["profiles"])
async def delete_profile(pid: str, _=Depends(require_auth)):
    if pid == settings_cache.get("default_profile_id"):
        raise HTTPException(400, "Cannot delete default profile")
    await db.profiles.delete_one({"id": pid})
    await db.displays.update_many({"profile_id": pid}, {"$set": {"profile_id": None}})
    await push_config()
    return {"ok": True}


@api.get("/displays", tags=["displays"])
async def get_displays(_=Depends(require_auth)):
    return await list_displays_data()


@api.patch("/displays/{did}", tags=["displays"])
async def patch_display(did: str, body: DisplayPatch, _=Depends(require_auth)):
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
async def delete_display(did: str, _=Depends(require_auth)):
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
async def display_action(did: str, body: DisplayAction, _=Depends(require_auth)):
    if body.action not in ("identify", "refresh", "restart"):
        raise HTTPException(400, "invalid action")
    ws = hub.displays.get(did)
    if not ws:
        raise HTTPException(409, "Display offline")
    await hub.send(ws, {"type": "action", "action": body.action})
    return {"ok": True}


@api.post("/displays/identify-all", tags=["displays"])
async def identify_all(_=Depends(require_auth)):
    for ws in list(hub.displays.values()):
        await hub.send(ws, {"type": "action", "action": "identify"})
    return {"ok": True, "count": len(hub.displays)}


def sd_status():
    return sd.status() if sd else {"available": False, "error": "not started", "devices": []}


@api.get("/streamdeck/status", tags=["streamdeck"])
async def streamdeck_status(_=Depends(require_auth)):
    return sd_status()


@api.get("/streamdeck/layouts", tags=["streamdeck"])
async def get_layouts(_=Depends(require_auth)):
    return {"layouts": layouts_cache}


@api.put("/streamdeck/layouts", tags=["streamdeck"])
async def put_layouts(body: LayoutsIn, _=Depends(require_auth)):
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
async def reset_layouts(_=Depends(require_auth)):
    return await put_layouts(LayoutsIn(layouts=default_layouts()))


@api.get("/backup", tags=["system"], summary="Back-up van alle instellingen")
async def backup(_=Depends(require_auth)):
    return {
        "app": "talmtijd", "version": VERSION, "exported_at": iso_now(),
        "settings": public_settings({k: v for k, v in settings_cache.items() if not k.startswith("_")}),
        "profiles": await db.profiles.find({}, {"_id": 0}).to_list(500),
        "displays": await db.displays.find({}, {"_id": 0}).to_list(500),
        "streamdeck_layouts": layouts_cache,
    }


@api.post("/restore", tags=["system"], summary="Instellingen herstellen uit back-up")
async def restore(data: dict, _=Depends(require_auth)):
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
async def upload_file(file: UploadFile = File(...), _=Depends(require_auth)):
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


# ---------------- WebSockets ----------------
@app.websocket("/api/ws/display")
async def ws_display(ws: WebSocket, display_id: str = Query(...)):
    await ws.accept()
    did = display_id[:40]
    ip = ws.headers.get("x-forwarded-for", "").split(",")[0].strip() or (ws.client.host if ws.client else "")
    existing = await db.displays.find_one({"id": did})
    if not existing:
        n = await db.displays.count_documents({}) + 1
        await db.displays.insert_one({"id": did, "name": f"Scherm {n:02d}", "profile_id": None, "enabled": True,
                                      "blackout": False, "created_at": iso_now()})
    await db.displays.update_one({"id": did}, {"$set": {"ip": ip, "last_seen": iso_now()}})
    old = hub.displays.get(did)
    if old:
        with suppress(Exception):
            await old.close()
    hub.displays[did] = ws
    hub.live[did] = {"connected_at": iso_now()}
    await refresh_display_total()
    await hub.send(ws, await display_config(did))
    await hub.send(ws, {"type": "state", "state": timer.snapshot()})
    try:
        while True:
            msg = await ws.receive_json()
            t = msg.get("type")
            if t == "ping":
                await ws.send_json({"type": "pong", "t0": msg.get("t0"), "ts": now_ms()})
            elif t in ("hello", "status"):
                info_fields = {k: msg.get(k) for k in ("hostname", "resolution", "orientation", "version", "temperature",
                                                        "connection_type", "user_agent", "uptime_s", "latency_ms", "sync_accuracy_ms")
                               if msg.get(k) is not None}
                hub.live[did] = {**hub.live.get(did, {}), **info_fields, "last_contact": iso_now()}
                if t == "hello":
                    upd = {"last_seen": iso_now(), **{k: v for k, v in info_fields.items() if k in ("hostname", "resolution", "orientation", "version", "user_agent", "connection_type")}}
                    if msg.get("name") and not existing:
                        upd["name"] = str(msg["name"])[:60]
                    await db.displays.update_one({"id": did}, {"$set": upd})
                    await hub.send(ws, await display_config(did))
                else:
                    await db.displays.update_one({"id": did}, {"$set": {"last_seen": iso_now()}})
    except (WebSocketDisconnect, Exception):
        pass
    finally:
        if hub.displays.get(did) is ws:
            hub.displays.pop(did, None)
            await db.displays.update_one({"id": did}, {"$set": {"last_seen": iso_now()}})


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


app.include_router(api)
app.add_middleware(CORSMiddleware, allow_credentials=True, allow_origins=os.environ.get("CORS_ORIGINS", "*").split(","),
                   allow_methods=["*"], allow_headers=["*"])

# On a Raspberry Pi / standalone install the backend also serves the built frontend.
STATIC_DIR = os.environ.get("STATIC_DIR")
if STATIC_DIR and Path(STATIC_DIR).is_dir():
    from fastapi.staticfiles import StaticFiles

    @app.get("/{path:path}", include_in_schema=False)
    async def spa(path: str):
        f = Path(STATIC_DIR) / path
        if path and f.is_file():
            return FileResponse(f)
        return FileResponse(Path(STATIC_DIR) / "index.html")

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
    if os.environ.get("STREAMDECK_ENABLED", "1") == "1":
        sd = StreamDeckService(asyncio.get_running_loop(), timer.snapshot, lambda: layouts_cache, display_counts, execute_command)
        sd.start()
    if os.environ.get("DISCOVERY_ENABLED", "1") == "1":
        discovery = Discovery(own_beacon, HTTP_PORT)
        await discovery.start()
    logger.info("Talmtijd %s started (storage=%s, role=%s, master_id=%s)", VERSION, STORAGE, settings_cache.get("device_role", "master"), settings_cache.get("master_id"))


@app.on_event("shutdown")
async def shutdown():
    app.state.tick.cancel()
    if sd:
        sd.stop()
    if discovery:
        discovery.stop()
    if client:
        client.close()
