"""Companion Satellite protocol (server side) so Satellite clients can connect to Talmtijd instead of Companion.

Reference: https://companion.free/for-developers/Satellite-API/  (line based TCP, default port 16622).
Devices register as 'pending' network Stream Decks and need administrator approval + a Master assignment.
NOTE: implemented from the protocol documentation; not yet verified against a real Companion Satellite client.
The protocol has no authentication: keep it disabled unless needed and never expose the port to the internet.
"""
import asyncio
import base64
import logging
import re

from streamdeck_service import MODEL_BY_KEYS, render_key

logger = logging.getLogger("talmtijd")
API_VERSION = "1.7.0"
ARG = re.compile(r'(\w+)=("(?:[^"\\]|\\.)*"|\S+)')


def parse(line: str):
    cmd, _, rest = line.strip().partition(" ")
    return cmd.upper(), {k.upper(): v.strip('"') for k, v in ARG.findall(rest)}


class SatelliteServer:
    def __init__(self, nd, port: int = 16622, host: str = "0.0.0.0"):
        self.nd, self.port, self.host, self.server = nd, port, host, None

    async def start(self):
        self.server = await asyncio.start_server(self.client, self.host, self.port)
        logger.warning("Companion Satellite server listening on %s:%d (no authentication - local network only)", self.host, self.port)

    async def stop(self):
        if self.server:
            self.server.close()

    async def client(self, reader, writer):
        peer = writer.get_extra_info("peername")
        devices = {}  # device id -> deck id

        async def send(line):
            writer.write((line + "\n").encode())
            await writer.drain()

        def sink_for(dev_id, bitmaps, color, text):
            async def sink(did, vis):
                for i, (label, bg, fg, icon) in enumerate(vis):
                    parts = [f"KEY-STATE DEVICEID={dev_id} KEY={i} TYPE=BUTTON"]
                    if bitmaps:
                        img = render_key((bitmaps, bitmaps), label, bg, fg, icon)
                        parts.append("BITMAP=" + base64.b64encode(img.tobytes()).decode())
                    if color:
                        parts.append(f"COLOR={bg}")
                    if text:
                        parts.append("TEXT=" + base64.b64encode((label or "").encode()).decode())
                    await send(" ".join(parts))
            return sink

        await send(f"BEGIN CompanionVersion=Talmtijd ApiVersion={API_VERSION}")
        try:
            while not reader.at_eof():
                raw = await asyncio.wait_for(reader.readline(), 60)
                if not raw:
                    break
                cmd, a = parse(raw.decode("utf-8", "ignore"))
                if cmd == "PING":
                    await send("PONG " + raw.decode().strip()[5:])
                elif cmd == "ADD-DEVICE":
                    dev = a.get("DEVICEID", "")[:64]
                    keys = int(a.get("KEYS_TOTAL") or 15)
                    did = f"sat:{dev}"
                    await self.nd.upsert_deck(did, {"source": "satellite", "serial": dev, "keys": keys, "model": MODEL_BY_KEYS.get(keys, "mk2"),
                                                    "deck_type": a.get("PRODUCT_NAME", "Satellite")[:40], "host": str(peer[0] if peer else "")})
                    self.nd.attach(did, sink_for(dev, int(a.get("BITMAPS") or 0), a.get("COLORS", "false") != "false",
                                                 a.get("TEXT", "false") == "true"), keys, MODEL_BY_KEYS.get(keys, "mk2"), "satellite")
                    devices[dev] = did
                    await send(f"ADD-DEVICE OK DEVICEID={dev}")
                elif cmd == "REMOVE-DEVICE":
                    dev = a.get("DEVICEID", "")
                    self.nd.detach(devices.pop(dev, f"sat:{dev}"))
                    await send(f"REMOVE-DEVICE OK DEVICEID={dev}")
                elif cmd in ("KEY-PRESS", "KEY-ROTATE"):
                    dev = a.get("DEVICEID", "")
                    if dev in devices and cmd == "KEY-PRESS":
                        ok, err = await self.nd.press(devices[dev], int(a.get("KEY") or 0), a.get("PRESSED", "false") in ("true", "1"))
                        if not ok and err:
                            logger.info("satellite %s key refused: %s", dev, err)
                elif cmd == "QUIT":
                    break
        except (asyncio.TimeoutError, ConnectionError, ValueError):
            pass
        finally:
            for did in devices.values():
                self.nd.detach(did)
            writer.close()
