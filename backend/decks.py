"""Network Stream Decks: Talmtijd Hub (USB on another computer) and Companion Satellite devices.

The Registry is authoritative: it keeps every network deck's page state, renders the key visuals from the
Master state (no countdown engine on the Hub) and routes key presses only to the explicitly assigned Master.
New Hubs/decks start as 'pending' and need administrator approval, like displays.
"""
import asyncio
import logging
import secrets
import time
from contextlib import suppress
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request, WebSocket, WebSocketDisconnect
from pydantic import BaseModel, Field

from registry import token_hash
from streamdeck_service import MODEL_BY_KEYS, key_visual

logger = logging.getLogger("talmtijd")
PAGE_ACTIONS = ("page_next", "page_prev", "page_goto")
NO_CMD = ("none", "timer_display", "status_displays", None, "")


class HubAnnounceIn(BaseModel):
    uuid: str = Field(min_length=8, max_length=64, pattern=r"^[A-Za-z0-9-]+$")
    name: str = Field(min_length=1, max_length=40)
    version: str = Field("", max_length=20)
    host: str = Field("", max_length=64)


class DeckPatch(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=40)
    master_id: Optional[str] = None


class DeckAction(BaseModel):
    action: str = Field(description="approve|reject|block|unblock|unassign|identify|remove")


def status_visuals(keys, title, sub, bg="#0B1528"):
    out = [("", "#000000", "#FFFFFF", None)] * keys
    out[0] = (title, bg, "#FFFFFF", None)
    if keys > 1:
        out[1] = (sub, "#000000", "#8A94A6", None)
    return out


class NetDecks:
    def __init__(self, db, reg, run_on_master, get_layouts, get_counts, iso_now):
        self.db, self.reg, self.run_on_master, self.get_layouts, self.get_counts, self.iso_now = db, reg, run_on_master, get_layouts, get_counts, iso_now
        self.docs = {}   # deck id -> registry doc (cache)
        self.live = {}   # deck id -> {sink, keys, model, page, pressed, vis, source, hub_id, seen}
        self.hubs = {}   # hub id -> {ws, session, last_seq, latency_ms, host, version}
        self.identify = {}

    async def load(self):
        self.docs = {d["id"]: d for d in await self.db.decks.find({}, {"_id": 0}).to_list(2000)}

    async def upsert_deck(self, did, info):
        doc = self.docs.get(did)
        now = self.iso_now()
        if not doc:
            doc = {"id": did, "status": "pending", "master_id": None, "name": info.get("name") or f"SD-{did[-6:].upper()}", "created_at": now, **info}
            await self.db.decks.insert_one(dict(doc))
            logger.info("new network Stream Deck %s (%s) pending approval", did, info.get("source"))
        else:
            doc.update(info)
            await self.db.decks.update_one({"id": did}, {"$set": {**info, "last_seen": now}})
        self.docs[did] = {**doc, "last_seen": now}

    def attach(self, did, sink, keys, model, source, hub_id=None):
        self.live[did] = {"sink": sink, "keys": keys, "model": model, "page": 0, "pressed": {}, "vis": None, "source": source, "hub_id": hub_id, "seen": time.time()}

    def detach(self, did):
        self.live.pop(did, None)

    # ---------- keys ----------
    def _layout(self, model):
        return self.get_layouts().get(model) or {"pages": [{"keys": []}]}

    def _key(self, e, idx):
        pages = self._layout(e["model"]).get("pages") or [{"keys": []}]
        keys = pages[min(e["page"], len(pages) - 1)].get("keys", [])
        return keys[idx] if idx < len(keys) else {"action": "none"}

    async def press(self, did, idx, pressed):
        """Returns (ok, error). Short/long press and pages resolved here; commands only to the assigned Master."""
        e, doc = self.live.get(did), self.docs.get(did)
        if not e or not doc:
            return False, "unknown_device"
        e["seen"] = time.time()
        if pressed:
            e["pressed"][idx] = time.time()
            return True, ""
        start = e["pressed"].pop(idx, time.time())
        key = self._key(e, idx)
        lay = self._layout(e["model"])
        is_long = (time.time() - start) * 1000 >= lay.get("long_press_ms", 600) and key.get("long_action", "none") != "none"
        action = key.get("long_action") if is_long else key.get("action", "none")
        value = key.get("long_value") if is_long else key.get("value")
        if doc.get("status") != "approved" or not doc.get("master_id"):
            return False, "not_authorized"
        pages = lay.get("pages") or []
        if action in PAGE_ACTIONS:
            e["page"] = ((e["page"] + (1 if action == "page_next" else -1)) % max(1, len(pages)) if action != "page_goto"
                         else max(0, min(int(value or 0), len(pages) - 1)))
            return True, ""
        if action in NO_CMD:
            return True, ""
        if self.reg.state_of(doc["master_id"]) is None:
            return False, "master_offline"
        await self.run_on_master(doc["master_id"], action, value, f"deck:{doc['name']}")
        return True, ""

    def visuals(self, did):
        e, doc = self.live[did], self.docs.get(did) or {}
        n = e["keys"]
        if self.identify.get(did, 0) > time.time():
            return [("ID" if i else doc.get("name", "")[:8], "#FF5E1A", "#FFFFFF", None) for i in range(n)]
        st = doc.get("status")
        if st != "approved":
            return status_visuals(n, "WACHT" if st == "pending" else "GEBLOKT", doc.get("name", "")[:10], "#0B1528" if st == "pending" else "#7F1D1D")
        if not doc.get("master_id"):
            return status_visuals(n, "STANDBY", doc.get("name", "")[:10])
        state = self.reg.state_of(doc["master_id"])
        if state is None:
            return status_visuals(n, "OFFLINE", "Master", "#7F1D1D")
        counts = self.get_counts()
        return [key_visual(self._key(e, i), state, counts) for i in range(n)]

    async def tick(self):
        while True:
            await asyncio.sleep(0.2)
            for did, e in list(self.live.items()):
                try:
                    vis = [list(v) for v in self.visuals(did)]
                    if vis != e["vis"]:
                        e["vis"] = vis
                        await e["sink"](did, vis)
                except Exception as exc:  # noqa: BLE001 - one bad deck must not stop the others
                    logger.warning("network deck %s render failed: %s", did, exc)

    async def set_fields(self, did, upd):
        if did not in self.docs:
            raise HTTPException(404, "Stream Deck not found")
        await self.db.decks.update_one({"id": did}, {"$set": upd})
        self.docs[did].update(upd)

    # ---------- hub connection ----------
    async def ws_hub(self, ws: WebSocket, hid: str, token: str):
        await ws.accept()
        hub = await self.db.hubs.find_one({"id": hid}, {"_id": 0})
        if not hub or not secrets.compare_digest(hub.get("cred_hash", ""), token_hash(token or "")) or hub.get("status") == "blocked":
            with suppress(Exception):
                await ws.send_json({"type": "unauthorized"})
                await ws.close()
            return
        old = self.hubs.get(hid)
        if old:
            with suppress(Exception):
                await old["ws"].close()
        info = {"ws": ws, "session": None, "last_seq": 0, "latency_ms": None, "decks": []}
        self.hubs[hid] = info
        await self.db.hubs.update_one({"id": hid}, {"$set": {"last_seen": self.iso_now()}})
        logger.info("Stream Deck Hub %s (%s) connected", hid, hub.get("name"))

        async def sink(did, vis):
            await ws.send_json({"type": "visuals", "deck": did.split(":", 1)[1], "keys": vis})

        try:
            await ws.send_json({"type": "hello", "hub": hub.get("name"), "server_ts": int(time.time() * 1000)})
            while True:
                msg = await ws.receive_json()
                t = msg.get("type")
                if t == "ping":
                    await ws.send_json({"type": "pong", "t0": msg.get("t0")})
                elif t == "latency":
                    info["latency_ms"] = msg.get("ms")
                elif t == "decks":
                    current = set()
                    for d in (msg.get("decks") or [])[:16]:
                        did = f"{hid}:{str(d.get('serial'))[:40]}"
                        current.add(did)
                        keys = int(d.get("keys") or 15)
                        await self.upsert_deck(did, {"source": "hub", "hub_id": hid, "serial": str(d.get("serial"))[:40], "keys": keys,
                                                     "model": MODEL_BY_KEYS.get(keys, "mk2"), "deck_type": str(d.get("deck_type", ""))[:40],
                                                     "firmware": d.get("firmware"), "vendor_id": d.get("vendor_id"), "product_id": d.get("product_id"),
                                                     "host": str(msg.get("host") or hub.get("host") or "")[:64]})
                        if did not in self.live:
                            self.attach(did, sink, keys, MODEL_BY_KEYS.get(keys, "mk2"), "hub", hid)
                    for did in [k for k, v in self.live.items() if v["hub_id"] == hid and k not in current]:
                        self.detach(did)
                    info["decks"] = sorted(current)
                elif t == "key":
                    session, seq = msg.get("session"), int(msg.get("seq") or 0)
                    if session == info["session"] and seq <= info["last_seq"]:  # duplicate / replay
                        await ws.send_json({"type": "ack", "seq": seq, "ok": True, "duplicate": True})
                        continue
                    info["session"], info["last_seq"] = session, seq
                    ok, err = await self.press(f"{hid}:{msg.get('deck')}", int(msg.get("key") or 0), bool(msg.get("pressed")))
                    await ws.send_json({"type": "ack", "seq": seq, "ok": ok, "error": err})
        except (WebSocketDisconnect, Exception):
            pass
        finally:
            if self.hubs.get(hid, {}).get("ws") is ws:
                self.hubs.pop(hid, None)
                for did in [k for k, v in self.live.items() if v["hub_id"] == hid]:
                    self.detach(did)
                logger.info("Stream Deck Hub %s disconnected", hid)


def build_deck_router(nd: NetDecks, require_admin, rate_ok):
    r = APIRouter()

    @r.post("/hubs/announce", tags=["streamdeck"], summary="Stream Deck Hub meldt zich aan (krijgt een geheime sleutel)")
    async def announce(body: HubAnnounceIn, request: Request):
        if not rate_ok(request):
            raise HTTPException(429, "too_many_requests")
        if await nd.db.hubs.find_one({"id": body.uuid}):
            raise HTTPException(409, "hub_exists")
        token = secrets.token_urlsafe(32)
        doc = {"id": body.uuid, "name": body.name.strip(), "version": body.version, "host": body.host, "status": "active",
               "cred_hash": token_hash(token), "created_at": nd.iso_now(), "ip": request.client.host if request.client else ""}
        await nd.db.hubs.insert_one(dict(doc))
        logger.info("Stream Deck Hub announced: %s %r", body.uuid, body.name)
        return {"id": body.uuid, "token": token}

    @r.websocket("/ws/hub")
    async def ws_hub(ws: WebSocket, id: str = Query(...), token: str = Query("")):
        await nd.ws_hub(ws, id[:64], token)

    @r.get("/registry/decks", tags=["streamdeck"], summary="Netwerk-Stream Decks (Hub / Satellite)")
    async def decks(_=Depends(require_admin)):
        out = []
        for d in nd.docs.values():
            e = nd.live.get(d["id"])
            hub = nd.hubs.get(d.get("hub_id") or "")
            out.append({**d, "online": bool(e), "page": e["page"] if e else None, "latency_ms": hub["latency_ms"] if hub else None,
                        "last_io": e["seen"] if e else None})
        return sorted(out, key=lambda x: (x["status"] != "pending", x["name"]))

    @r.get("/registry/hubs", tags=["streamdeck"])
    async def hubs(_=Depends(require_admin)):
        docs = await nd.db.hubs.find({}, {"_id": 0, "cred_hash": 0}).to_list(500)
        return [{**h, "online": h["id"] in nd.hubs, "latency_ms": nd.hubs.get(h["id"], {}).get("latency_ms"),
                 "decks": nd.hubs.get(h["id"], {}).get("decks", [])} for h in docs]

    @r.patch("/registry/decks/{did:path}", tags=["streamdeck"])
    async def patch(did: str, body: DeckPatch, _=Depends(require_admin)):
        upd = body.model_dump(exclude_unset=True)
        if upd.get("master_id"):
            if (nd.docs.get(did) or {}).get("status") != "approved":
                raise HTTPException(400, "approve_first")
            if not await nd.db.masters.find_one({"id": upd["master_id"]}) and upd["master_id"] != nd.reg.local_id:
                raise HTTPException(400, "Unknown master")
        await nd.set_fields(did, upd)
        logger.info("network deck %s updated %s", did, list(upd))
        return {"ok": True}

    @r.post("/registry/decks/{did:path}/action", tags=["streamdeck"])
    async def action(did: str, body: DeckAction, _=Depends(require_admin)):
        a = body.action
        if did not in nd.docs:
            raise HTTPException(404, "Stream Deck not found")
        if a == "approve":
            await nd.set_fields(did, {"status": "approved"})
        elif a in ("reject", "block"):
            await nd.set_fields(did, {"status": "blocked" if a == "block" else "rejected", "master_id": None})
        elif a == "unblock":
            await nd.set_fields(did, {"status": "pending"})
        elif a == "unassign":
            await nd.set_fields(did, {"master_id": None})
        elif a == "identify":
            nd.identify[did] = time.time() + 8
        elif a == "remove":
            await nd.db.decks.delete_one({"id": did})
            nd.docs.pop(did, None)
        else:
            raise HTTPException(400, "invalid action")
        logger.info("network deck %s action %s", did, a)
        return {"ok": True}

    return r
