"""Central Display Registry: screen announcement, authorization, Master registry, assignment and state relay.

The registry never runs a countdown itself: it relays the authoritative snapshot of the assigned Master
(local engine in this process, or remote Masters connected via /api/ws/master) to approved, assigned screens.
"""
import asyncio
import hashlib
import hmac
import logging
import secrets
import time
from collections import defaultdict, deque
from contextlib import suppress
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request, WebSocket, WebSocketDisconnect
from pydantic import BaseModel, Field

logger = logging.getLogger("registry")
CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
STATUSES = ("pending", "approved", "rejected", "blocked")


def short_code(uid: str) -> str:
    h = int(hashlib.sha256(uid.encode()).hexdigest(), 16)
    return "".join(CODE_ALPHABET[(h >> (5 * i)) % len(CODE_ALPHABET)] for i in range(6))


def token_hash(tok: str) -> str:
    return hashlib.sha256(tok.encode()).hexdigest()


def direct_key(secret: str, sid: str, mid: str, rev: int) -> str:
    """Per-assignment credential for the direct Master fallback; changes with every assignment revision."""
    return hmac.new(secret.encode(), f"{sid}|{mid}|{rev}".encode(), hashlib.sha256).hexdigest()[:40]


class AnnounceIn(BaseModel):
    uuid: str = Field(min_length=8, max_length=64, pattern=r"^[A-Za-z0-9-]+$")
    name: str = Field(min_length=1, max_length=60)
    session_id: Optional[str] = Field(None, max_length=64)
    device_type: Optional[str] = Field(None, max_length=40)
    browser: Optional[str] = Field(None, max_length=160)
    resolution: Optional[str] = Field(None, max_length=20)
    viewport: Optional[str] = Field(None, max_length=20)
    version: Optional[str] = Field(None, max_length=20)


class ScreenPatch(BaseModel):
    name: Optional[str] = Field(None, max_length=60)
    profile_id: Optional[str] = None
    group: Optional[str] = Field(None, max_length=40)
    master_id: Optional[str] = None
    identify_color: Optional[str] = Field(None, max_length=9)
    blackout: Optional[bool] = None


class GroupIn(BaseModel):
    name: str = Field(min_length=1, max_length=40)


class GroupAction(BaseModel):
    action: str = Field(description="assign|unassign|blackout|show|identify|identify_off|approve")
    master_id: Optional[str] = None


class ScreenAction(BaseModel):
    action: str = Field(description="approve|reject|block|unblock|identify|identify_off|unassign|blackout|show|refresh|restart_kiosk|reboot")


class BulkIn(BaseModel):
    ids: List[str]
    action: str = Field(description="approve|reject|block|unblock|unassign|assign|remove|identify")
    master_id: Optional[str] = None


class MasterPatch(BaseModel):
    name: Optional[str] = Field(None, max_length=60)
    discipline: Optional[str] = Field(None, max_length=60)
    blocked: Optional[bool] = None


class Registry:
    def __init__(self, ctx):
        self.c = ctx  # db, settings, local_snapshot, require_admin, iso_now, now_ms, version, profile_defaults
        self.conns = {}  # screen id -> ws
        self.live = {}  # screen id -> live metrics
        self.assign = {}  # screen id -> (status, master_id, rev)
        self.master_ws = {}  # remote master id -> ws
        self.master_state = {}  # remote master id -> rebased snapshot
        self.master_live = {}  # remote master id -> {rtt_ms, last}
        self.hits = defaultdict(deque)
        self.group_blackout = {}  # group id -> all members blacked out (Stream Deck key colour)

    @property
    def db(self):
        return self.c.db

    @property
    def local_id(self):
        return self.c.settings["master_id"]

    async def ensure_local_master(self):
        s = self.c.settings
        await self.db.masters.update_one({"id": self.local_id}, {"$set": {
            "id": self.local_id, "name": s["master_name"], "discipline": s.get("event_name", ""), "local": True,
            "version": self.c.version, "last_seen": self.c.iso_now()}}, upsert=True)

    # ---------- state ----------
    def state_of(self, mid):
        if mid == self.local_id:
            return self.c.local_snapshot()
        return self.master_state.get(mid) if mid in self.master_ws else None

    async def send(self, ws, msg):
        with suppress(Exception):
            await ws.send_json(msg)

    async def relay(self, mid):
        snap = self.state_of(mid)
        for sid, ws in list(self.conns.items()):
            st, m, rev = self.assign.get(sid, (None, None, 0))
            if st == "approved" and m == mid:
                await self.send(ws, {"type": "state", "state": snap, "rev": rev, "master_id": mid})

    async def master_info(self, mid):
        m = await self.db.masters.find_one({"id": mid}, {"_id": 0}) or {}
        return m

    async def push(self, sid):
        """Send the authoritative screen status; protected data only when approved and assigned."""
        doc = await self.db.screens.find_one({"id": sid}, {"_id": 0, "cred_hash": 0})
        ws = self.conns.get(sid)
        if not doc or not ws:
            return
        mid = doc.get("master_id") if doc["status"] == "approved" else None
        self.assign[sid] = (doc["status"], mid, doc.get("rev", 0))
        m = await self.master_info(mid) if mid else None
        direct = None
        if m and not m.get("local") and m.get("address") and self.c.settings.get("master_join_key"):
            direct = {"url": m["address"], "key": direct_key(self.c.settings["master_join_key"], sid, mid, doc.get("rev", 0))}
        await self.send(ws, {"type": "screen", "id": sid, "name": doc["name"], "short_code": doc["short_code"],
                             "status": doc["status"], "rev": doc.get("rev", 0), "identify_color": doc.get("identify_color"),
                             "blackout": bool(doc.get("blackout")), "group": doc.get("group") or "", "direct": direct,
                             "master": {"id": mid, "name": m.get("name"), "discipline": m.get("discipline")} if m else None})
        if mid:
            s = self.c.settings
            pid = doc.get("profile_id") or s.get("default_profile_id", "atleet")
            prof = await self.db.profiles.find_one({"id": pid}, {"_id": 0}) or await self.db.profiles.find_one({"id": "atleet"}, {"_id": 0}) or {}
            await self.send(ws, {"type": "config", "rev": doc.get("rev", 0), "profile": {**self.c.profile_defaults, **prof},
                                 "master": {"master_id": mid, "master_name": m.get("name"), "event_name": m.get("discipline"),
                                            "sync_loss_mode": s["sync_loss_mode"], "sync_loss_grace_s": s["sync_loss_grace_s"]}})
            await self.send(ws, {"type": "state", "state": self.state_of(mid), "rev": doc.get("rev", 0), "master_id": mid})

    async def push_all(self):
        for sid in list(self.conns):
            await self.push(sid)

    # ---------- listing ----------
    async def list_screens(self):
        docs = await self.db.screens.find({}, {"_id": 0, "cred_hash": 0}).sort("created_at", 1).to_list(2000)
        names = {m["id"]: m.get("name") for m in await self.db.masters.find({}, {"_id": 0}).to_list(500)}
        for d in docs:
            d["online"] = d["id"] in self.conns
            d["master_name"] = names.get(d.get("master_id"))
            d.update({k: v for k, v in self.live.get(d["id"], {}).items() if not k.startswith("_")})
        return docs

    async def list_masters(self):
        docs = await self.db.masters.find({}, {"_id": 0}).sort("created_at", 1).to_list(500)
        counts = defaultdict(lambda: [0, 0])
        for sid, (st, mid, _) in self.assign.items():
            if mid and st == "approved":
                counts[mid][0] += 1
        for d in await self.db.screens.find({"status": "approved"}, {"_id": 0, "master_id": 1}).to_list(2000):
            if d.get("master_id"):
                counts[d["master_id"]][1] += 1
        for d in docs:
            local = d.get("local") and d["id"] == self.local_id
            d["online"] = bool(local or d["id"] in self.master_ws)
            snap = self.state_of(d["id"]) if d["online"] else None
            d["timer_status"] = snap["status"] if snap else None
            d["remaining_ms"] = snap["remaining_ms"] if snap else None
            d["rtt_ms"] = self.master_live.get(d["id"], {}).get("rtt_ms")
            d["screens_online"], d["screens_assigned"] = counts[d["id"]]
        return docs

    def counts_for_local(self):
        online = sum(1 for sid in self.conns if self.assign.get(sid, (None, None))[1] == self.local_id)
        return online, max(online, self.c.settings.get("_local_assigned", 0))

    async def refresh_counts(self):
        self.c.settings["_local_assigned"] = await self.db.screens.count_documents({"status": "approved", "master_id": self.local_id})

    # ---------- mutations ----------
    async def set_fields(self, sid, upd, bump=False):
        doc = await self.db.screens.find_one({"id": sid}, {"_id": 0})
        if not doc:
            raise HTTPException(404, "Screen not found")
        if bump:
            upd["rev"] = doc.get("rev", 0) + 1
        await self.db.screens.update_one({"id": sid}, {"$set": upd})
        await self.push(sid)
        await self.refresh_counts()
        if "blackout" in upd or "group" in upd:
            await self.refresh_group_state()
        if bump:
            for mid in {doc.get("master_id"), upd.get("master_id", doc.get("master_id"))} - {None}:
                await self.sync_allow(mid)
        return doc

    async def sync_allow(self, mid):
        """Tell a remote Master which screens (and revisions) may connect to it directly when the registry is down."""
        ws = self.master_ws.get(mid)
        if not ws:
            return
        docs = await self.db.screens.find({"status": "approved", "master_id": mid}, {"_id": 0, "id": 1, "rev": 1}).to_list(2000)
        await self.send(ws, {"type": "allow", "screens": {d["id"]: d.get("rev", 0) for d in docs}})

    async def assign_master(self, sid, mid):
        doc = await self.db.screens.find_one({"id": sid}, {"_id": 0})
        if not doc:
            raise HTTPException(404, "Screen not found")
        if mid:
            if doc["status"] != "approved":
                raise HTTPException(409, "screen_not_approved")
            m = await self.db.masters.find_one({"id": mid})
            if not m or m.get("blocked"):
                raise HTTPException(400, "unknown_or_blocked_master")
        if doc.get("master_id") == mid:
            return
        logger.info("screen %s (%s) assignment %s -> %s", sid, doc["name"], doc.get("master_id"), mid)
        await self.set_fields(sid, {"master_id": mid}, bump=True)

    async def action(self, sid, action):
        if action == "approve":
            await self.set_fields(sid, {"status": "approved", "approved_at": self.c.iso_now()}, bump=True)
        elif action == "reject":
            await self.set_fields(sid, {"status": "rejected", "master_id": None}, bump=True)
        elif action == "block":
            await self.set_fields(sid, {"status": "blocked", "master_id": None}, bump=True)
            ws = self.conns.pop(sid, None)
            if ws:
                with suppress(Exception):
                    await ws.close()
        elif action == "unblock":
            await self.set_fields(sid, {"status": "pending"}, bump=True)
        elif action == "unassign":
            await self.assign_master(sid, None)
        elif action in ("blackout", "show"):
            await self.set_fields(sid, {"blackout": action == "blackout"})
        elif action in ("identify", "identify_off", "refresh", "restart_kiosk", "reboot"):
            ws = self.conns.get(sid)
            if not ws:
                raise HTTPException(409, "Display offline")
            if action in ("restart_kiosk", "reboot") and not self.live.get(sid, {}).get("agent"):
                raise HTTPException(409, "No watchdog agent on this display")
            doc = await self.db.screens.find_one({"id": sid}, {"_id": 0})
            await self.send(ws, {"type": "action", "action": action, "color": doc.get("identify_color") or "#FF5E1A"})
        else:
            raise HTTPException(400, "invalid action")
        logger.info("screen %s action %s", sid, action)

    async def refresh_group_state(self):
        mem = defaultdict(list)
        for d in await self.db.screens.find({"group": {"$nin": [None, ""]}}, {"_id": 0, "group": 1, "blackout": 1}).to_list(2000):
            mem[d["group"]].append(bool(d.get("blackout")))
        self.group_blackout = {g["id"]: bool(mem[g["id"]]) and all(mem[g["id"]])
                               for g in await self.db.screen_groups.find({}, {"_id": 0, "id": 1}).to_list(200)}

    async def group_action(self, gid, action, master_id=None):
        if not await self.db.screen_groups.find_one({"id": gid}):
            raise HTTPException(404, "Group not found")
        if action not in GROUP_ACTIONS:
            raise HTTPException(400, "invalid action")
        done, errors = 0, {}
        for d in await self.db.screens.find({"group": gid}, {"_id": 0, "id": 1, "status": 1}).to_list(2000):
            try:
                if action == "assign":
                    await self.assign_master(d["id"], master_id)
                elif action in ("identify", "identify_off") and d["id"] not in self.conns:
                    continue
                elif action == "approve" and d["status"] in ("approved", "blocked"):
                    continue
                else:
                    await self.action(d["id"], action)
                done += 1
            except HTTPException as exc:
                errors[d["id"]] = exc.detail
        await self.refresh_group_state()
        logger.info("group %s action %s: %d done, %d errors", gid, action, done, len(errors))
        return {"done": done, "errors": errors}

    async def remove(self, sid):
        doc = await self.db.screens.find_one({"id": sid}, {"_id": 0, "master_id": 1}) or {}
        await self.db.screens.delete_one({"id": sid})
        if doc.get("master_id"):
            await self.sync_allow(doc["master_id"])
        self.assign.pop(sid, None)
        self.live.pop(sid, None)
        ws = self.conns.pop(sid, None)
        if ws:
            await self.send(ws, {"type": "removed"})
            with suppress(Exception):
                await ws.close()
        await self.refresh_counts()

    # ---------- announce ----------
    def rate_ok(self, ip):
        q = self.hits[ip]
        now = time.time()
        while q and now - q[0] > 60:
            q.popleft()
        if len(q) >= 20:
            return False
        q.append(now)
        return True

    async def announce(self, body: AnnounceIn, ip: str, rate_key: str = ""):
        if not self.rate_ok(rate_key or ip):
            raise HTTPException(429, "Too many registrations")
        if await self.db.screens.count_documents({"status": "pending"}) >= 500:
            raise HTTPException(429, "Registry full")
        if await self.db.screens.find_one({"id": body.uuid}):
            raise HTTPException(409, "uuid_taken")  # never re-issue credentials for an existing identity
        token = secrets.token_urlsafe(32)
        now = self.c.iso_now()
        doc = {**body.model_dump(exclude={"uuid"}), "id": body.uuid, "short_code": short_code(body.uuid), "status": "pending",
               "master_id": None, "rev": 0, "profile_id": None, "group": "", "cred_hash": token_hash(token), "ip": ip,
               "created_at": now, "last_seen": now, "announced_at": now}
        await self.db.screens.insert_one(dict(doc))
        logger.info("screen announced: %s '%s' from %s", body.uuid, body.name, ip)
        return {"id": body.uuid, "token": token, "short_code": doc["short_code"], "status": "pending"}

    # ---------- websocket: screen ----------
    async def ws_screen(self, ws: WebSocket, sid: str, token: str):
        await ws.accept()
        doc = await self.db.screens.find_one({"id": sid}, {"_id": 0})
        if not doc or not secrets.compare_digest(doc.get("cred_hash", ""), token_hash(token or "")):
            await self.send(ws, {"type": "unauthorized"})
            await ws.close()
            return
        if doc["status"] == "blocked":
            await self.send(ws, {"type": "screen", "id": sid, "name": doc["name"], "short_code": doc["short_code"], "status": "blocked", "rev": doc.get("rev", 0), "master": None})
            await ws.close()
            return
        ip = ws.headers.get("x-forwarded-for", "").split(",")[0].strip() or (ws.client.host if ws.client else "")
        await self.apply_persistence(doc)
        await self.db.screens.update_one({"id": sid}, {"$set": {"ip": ip, "last_seen": self.c.iso_now()}})
        old = self.conns.get(sid)
        if old:
            with suppress(Exception):
                await old.close()
        self.conns[sid] = ws
        self.live[sid] = {"recoveries": self.live.get(sid, {}).get("recoveries", 0), "connected_at": self.c.iso_now(), "_last_status": time.time()}
        await self.push(sid)
        await self.refresh_counts()
        try:
            while True:
                msg = await ws.receive_json()
                t = msg.get("type")
                if t == "ping":
                    await ws.send_json({"type": "pong", "t0": msg.get("t0"), "ts": self.c.now_ms()})
                elif t == "status":
                    keys = ("resolution", "viewport", "orientation", "version", "temperature", "connection_type", "uptime_s", "latency_ms",
                            "sync_accuracy_ms", "agent", "agent_version", "render_lag_ms", "system_uptime_s", "hostname", "session_id")
                    self.live[sid] = {**self.live.get(sid, {}), **{k: msg.get(k) for k in keys if msg.get(k) is not None},
                                      "last_contact": self.c.iso_now(), "_last_status": time.time()}
                elif t == "action_result":
                    logger.log(logging.INFO if msg.get("ok") else logging.WARNING, "screen %s action %s ok=%s %s", sid, msg.get("action"), msg.get("ok"), msg.get("error") or "")
        except (WebSocketDisconnect, Exception):
            pass
        finally:
            if self.conns.get(sid) is ws:
                self.conns.pop(sid, None)
                await self.db.screens.update_one({"id": sid}, {"$set": {"last_seen": self.c.iso_now()}})

    async def apply_persistence(self, doc):
        """After a restart (offline > 60 s) apply the configured assignment persistence policy."""
        from datetime import datetime
        policy = self.c.settings.get("screen_persistence", "remember")
        if policy == "remember" or doc["status"] != "approved":
            return
        try:
            offline = time.time() - datetime.fromisoformat(doc["last_seen"]).timestamp()
        except (KeyError, ValueError):
            offline = 0
        if offline < 60:
            return
        upd = {"master_id": None, "rev": doc.get("rev", 0) + 1}
        if policy == "reapprove":
            upd["status"] = "pending"
        await self.db.screens.update_one({"id": doc["id"]}, {"$set": upd})
        logger.info("screen %s: persistence policy %s applied after %ds offline", doc["id"], policy, offline)

    # ---------- websocket: remote master ----------
    async def ws_master(self, ws: WebSocket, mid: str, key: str):
        await ws.accept()
        join = self.c.settings.get("master_join_key", "")
        m = await self.db.masters.find_one({"id": mid}, {"_id": 0})
        if not join or not secrets.compare_digest(key or "", join) or (m and m.get("blocked")) or mid == self.local_id:
            await self.send(ws, {"type": "unauthorized"})
            await ws.close()
            return
        ip = ws.headers.get("x-forwarded-for", "").split(",")[0].strip() or (ws.client.host if ws.client else "")
        if not m:
            await self.db.masters.insert_one({"id": mid, "name": mid, "discipline": "", "local": False, "blocked": False, "created_at": self.c.iso_now()})
        self.master_ws[mid] = ws
        self.master_live[mid] = {"rtt_ms": None}
        logger.info("remote master %s connected from %s", mid, ip)

        async def pinger():
            while True:
                await self.send(ws, {"type": "ping", "t0": self.c.now_ms()})
                await asyncio.sleep(2)

        ptask = asyncio.create_task(pinger())
        try:
            while True:
                msg = await ws.receive_json()
                t = msg.get("type")
                if t == "pong":
                    self.master_live[mid]["rtt_ms"] = self.c.now_ms() - msg.get("t0", 0)
                elif t == "hello":
                    upd = {k: str(msg.get(k))[:80] for k in ("address", "version") if msg.get(k)}
                    if not (m or {}).get("name_locked"):
                        upd.update({k: str(msg[k])[:60] for k in ("name", "discipline") if msg.get(k)})
                    await self.db.masters.update_one({"id": mid}, {"$set": {**upd, "ip": ip, "last_seen": self.c.iso_now()}})
                    await self.push_all()
                    await self.sync_allow(mid)
                elif t == "state" and isinstance(msg.get("state"), dict):
                    one_way = (self.master_live[mid].get("rtt_ms") or 0) / 2
                    st = msg["state"]
                    self.master_state[mid] = {**st, "server_ts": int(self.c.now_ms() - one_way)}  # rebase to registry clock
                    meta = (msg.get("name"), msg.get("discipline"))
                    if meta[0] and meta != self.master_live[mid].get("meta"):
                        self.master_live[mid]["meta"] = meta
                        cur = await self.db.masters.find_one({"id": mid}, {"_id": 0}) or {}
                        if not cur.get("name_locked"):
                            await self.db.masters.update_one({"id": mid}, {"$set": {"name": str(meta[0])[:60], "discipline": str(meta[1] or "")[:60]}})
                            await self.push_all()
                    await self.relay(mid)
        except (WebSocketDisconnect, Exception):
            pass
        finally:
            ptask.cancel()
            if self.master_ws.get(mid) is ws:
                self.master_ws.pop(mid, None)
                self.master_state.pop(mid, None)
                await self.db.masters.update_one({"id": mid}, {"$set": {"last_seen": self.c.iso_now()}})
                await self.relay(mid)  # screens get state=None -> sync-loss behaviour
                logger.warning("remote master %s disconnected", mid)


OPERATOR_GROUP_ACTIONS = ("blackout", "show")
GROUP_ACTIONS = ("assign", "unassign", "blackout", "show", "identify", "identify_off", "approve")


def build_router(reg: Registry, require_admin, require_auth):
    r = APIRouter(prefix="/api")

    @r.post("/screens/announce", tags=["registry"], summary="Scherm meldt zich aan (wacht op goedkeuring)")
    async def announce(body: AnnounceIn, request: Request):
        xff = [x.strip() for x in request.headers.get("x-forwarded-for", "").split(",") if x.strip()]
        peer = request.client.host if request.client else ""
        # rate limit on the hop added by our own proxy (not spoofable); first hop is informational only
        return await reg.announce(body, xff[0] if xff else peer, rate_key=xff[-1] if xff else peer)

    @r.get("/registry/screens", tags=["registry"])
    async def screens(_=Depends(require_admin)):
        return await reg.list_screens()

    @r.patch("/registry/screens/{sid}", tags=["registry"])
    async def patch_screen(sid: str, body: ScreenPatch, _=Depends(require_admin)):
        upd = body.model_dump(exclude_unset=True)
        if "master_id" in upd:
            await reg.assign_master(sid, upd.pop("master_id") or None)
        if upd.get("profile_id") and not await reg.db.profiles.find_one({"id": upd["profile_id"]}):
            raise HTTPException(400, "Unknown profile")
        if upd.get("group") and not await reg.db.screen_groups.find_one({"id": upd["group"]}):
            raise HTTPException(400, "Unknown group")
        if upd:
            await reg.set_fields(sid, upd)
        return {"ok": True}

    @r.post("/registry/screens/{sid}/action", tags=["registry"])
    async def screen_action(sid: str, body: ScreenAction, _=Depends(require_admin)):
        await reg.action(sid, body.action)
        return {"ok": True}

    @r.delete("/registry/screens/{sid}", tags=["registry"])
    async def remove_screen(sid: str, _=Depends(require_admin)):
        await reg.remove(sid)
        return {"ok": True}

    @r.post("/registry/screens/bulk", tags=["registry"])
    async def bulk(body: BulkIn, _=Depends(require_admin)):
        done, errors = 0, {}
        for sid in body.ids[:500]:
            try:
                if body.action == "assign":
                    await reg.assign_master(sid, body.master_id)
                elif body.action == "remove":
                    await reg.remove(sid)
                else:
                    await reg.action(sid, body.action)
                done += 1
            except HTTPException as exc:
                errors[sid] = exc.detail
        return {"done": done, "errors": errors}

    @r.get("/registry/masters", tags=["registry"])
    async def masters(_=Depends(require_admin)):
        return await reg.list_masters()

    @r.patch("/registry/masters/{mid}", tags=["registry"])
    async def patch_master(mid: str, body: MasterPatch, _=Depends(require_admin)):
        upd = body.model_dump(exclude_unset=True)
        if mid == reg.local_id and upd.get("blocked"):
            raise HTTPException(400, "Cannot block the local Master")
        if "name" in upd or "discipline" in upd:
            upd["name_locked"] = True
        res = await reg.db.masters.update_one({"id": mid}, {"$set": upd})
        if not res.matched_count:
            raise HTTPException(404, "Master not found")
        if upd.get("blocked"):
            ws = reg.master_ws.get(mid)
            if ws:
                with suppress(Exception):
                    await ws.close()
        await reg.push_all()
        return {"ok": True}

    @r.delete("/registry/masters/{mid}", tags=["registry"])
    async def delete_master(mid: str, _=Depends(require_admin)):
        if mid == reg.local_id:
            raise HTTPException(400, "Cannot remove the local Master")
        for d in await reg.db.screens.find({"master_id": mid}, {"_id": 0, "id": 1}).to_list(2000):
            await reg.assign_master(d["id"], None)
        await reg.db.masters.delete_one({"id": mid})
        ws = reg.master_ws.get(mid)
        if ws:
            with suppress(Exception):
                await ws.close()
        return {"ok": True}

    @r.get("/registry/groups", tags=["registry"], summary="Schermgroepen met leden")
    async def groups(who=Depends(require_auth)):
        docs = await reg.db.screen_groups.find({}, {"_id": 0}).sort("created_at", 1).to_list(200)
        screens = await reg.db.screens.find({"group": {"$nin": [None, ""]}}, {"_id": 0, "id": 1, "group": 1, "blackout": 1, "master_id": 1}).to_list(2000)
        for g in docs:
            mem = [d for d in screens if d.get("group") == g["id"]]
            g["count"] = len(mem)
            g["online"] = sum(1 for d in mem if d["id"] in reg.conns)
            g["blackout"] = bool(mem) and all(d.get("blackout") for d in mem)
            masters = {d.get("master_id") for d in mem}
            g["master_id"] = masters.pop() if len(masters) == 1 else (None if not mem else "mixed")
            reg.group_blackout[g["id"]] = g["blackout"]
        if who not in ("session_admin", "api"):  # operator: only what blackout/show needs
            return [{k: g[k] for k in ("id", "name", "count", "online", "blackout")} for g in docs]
        return docs

    @r.post("/registry/groups", tags=["registry"])
    async def create_group(body: GroupIn, _=Depends(require_admin)):
        name = body.name.strip()
        if not name:
            raise HTTPException(422, "name_required")
        if await reg.db.screen_groups.find_one({"name": name}):
            raise HTTPException(409, "group_exists")
        doc = {"id": "G-" + secrets.token_hex(4), "name": name, "created_at": reg.c.iso_now()}
        await reg.db.screen_groups.insert_one(dict(doc))
        return doc

    @r.patch("/registry/groups/{gid}", tags=["registry"])
    async def rename_group(gid: str, body: GroupIn, _=Depends(require_admin)):
        if not body.name.strip():
            raise HTTPException(422, "name_required")
        if await reg.db.screen_groups.find_one({"name": body.name.strip(), "id": {"$ne": gid}}):
            raise HTTPException(409, "group_exists")
        res = await reg.db.screen_groups.update_one({"id": gid}, {"$set": {"name": body.name.strip()}})
        if not res.matched_count:
            raise HTTPException(404, "Group not found")
        return {"ok": True}

    @r.delete("/registry/groups/{gid}", tags=["registry"], summary="Groep verwijderen (schermen blijven bestaan)")
    async def delete_group(gid: str, _=Depends(require_admin)):
        if not await reg.db.screen_groups.find_one({"id": gid}):
            raise HTTPException(404, "Group not found")
        await reg.db.screens.update_many({"group": gid}, {"$set": {"group": ""}})
        await reg.db.screen_groups.delete_one({"id": gid})
        await reg.refresh_group_state()
        return {"ok": True}

    @r.post("/registry/groups/{gid}/action", tags=["registry"], summary="Actie op alle schermen van een groep (bediener: alleen blackout/show)")
    async def group_action(gid: str, body: GroupAction, who=Depends(require_auth)):
        if who not in ("session_admin", "api") and body.action not in OPERATOR_GROUP_ACTIONS:
            raise HTTPException(403, "Administrator permission required")
        if body.action == "assign" and not body.master_id:
            raise HTTPException(400, "master_id required")
        return await reg.group_action(gid, body.action, body.master_id)

    @r.websocket("/ws/screen")
    async def ws_screen(ws: WebSocket, id: str = Query(...), token: str = Query("")):
        await reg.ws_screen(ws, id[:64], token)

    @r.websocket("/ws/master")
    async def ws_master(ws: WebSocket, id: str = Query(...), key: str = Query("")):
        await reg.ws_master(ws, id[:40], key)

    return r


class DirectHub:
    """Master side of the fallback: screens assigned by the registry may connect here directly while the registry is down."""

    def __init__(self, db, snapshot, now_ms, secret):
        self.db, self.snapshot, self.now_ms, self.secret = db, snapshot, now_ms, secret
        self.allow = {}  # screen id -> assignment rev (as last told by the registry)
        self.conns = {}  # screen id -> (ws, rev)

    async def load(self):
        doc = await self.db.settings.find_one({"id": "direct_allow"}, {"_id": 0}) or {}
        self.allow = doc.get("screens") or {}

    async def set_allow(self, screens: dict):
        self.allow = {str(k): int(v) for k, v in screens.items()}
        await self.db.settings.update_one({"id": "direct_allow"}, {"$set": {"screens": self.allow}}, upsert=True)
        for sid, (ws, rev) in list(self.conns.items()):
            if self.allow.get(sid) != rev:  # reassigned / unassigned / removed -> stop serving at once
                await self.drop(sid, ws)

    async def drop(self, sid, ws):
        self.conns.pop(sid, None)
        with suppress(Exception):
            await ws.send_json({"type": "revoked"})
            await ws.close()

    async def relay(self):
        snap = self.snapshot()
        for sid, (ws, rev) in list(self.conns.items()):
            with suppress(Exception):
                await ws.send_json({"type": "state", "state": snap, "rev": rev})

    async def serve(self, ws: WebSocket, sid: str, rev: int, key: str, mid: str):
        await ws.accept()
        ok = self.secret and self.allow.get(sid) == rev and secrets.compare_digest(key or "", direct_key(self.secret, sid, mid, rev))
        if not ok:
            with suppress(Exception):
                await ws.send_json({"type": "unauthorized"})
                await ws.close()
            return
        old = self.conns.get(sid)
        if old:
            with suppress(Exception):
                await old[0].close()
        self.conns[sid] = (ws, rev)
        logger.warning("screen %s connected DIRECTLY (registry fallback, rev %s)", sid, rev)
        with suppress(Exception):
            await ws.send_json({"type": "state", "state": self.snapshot(), "rev": rev})
        try:
            while True:
                msg = await ws.receive_json()
                if msg.get("type") == "ping":
                    await ws.send_json({"type": "pong", "t0": msg.get("t0"), "ts": self.now_ms()})
        except (WebSocketDisconnect, Exception):
            pass
        finally:
            if self.conns.get(sid, (None,))[0] is ws:
                self.conns.pop(sid, None)
                logger.info("direct screen %s disconnected", sid)
