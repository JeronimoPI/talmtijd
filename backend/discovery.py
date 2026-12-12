"""LAN discovery: Masters broadcast a UDP beacon; every Talmtijd node listens and keeps a peer list."""
import asyncio
import json
import logging
import socket
import time

logger = logging.getLogger("discovery")
DISCOVERY_PORT = 41234


def local_ips():
    ips = set()
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("10.255.255.255", 1))
        ips.add(s.getsockname()[0])
        s.close()
    except OSError:
        pass
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            ips.add(info[4][0])
    except OSError:
        pass
    return sorted(i for i in ips if not i.startswith("127."))


class _Proto(asyncio.DatagramProtocol):
    def __init__(self, svc):
        self.svc = svc

    def datagram_received(self, data, addr):
        try:
            msg = json.loads(data.decode())
        except Exception:
            return
        if msg.get("app") == "talmtijd" and msg.get("master_id"):
            self.svc.on_beacon(msg, addr[0])


class Discovery:
    def __init__(self, get_beacon, http_port: int):
        self.get_beacon = get_beacon  # returns dict or None (None = do not announce, e.g. client role)
        self.http_port = http_port
        self.peers = {}
        self.error = ""
        self.transport = None
        self.task = None

    def on_beacon(self, msg, ip):
        own = (self.get_beacon() or {}).get("master_id")
        key = f"{msg['master_id']}@{ip}"
        self.peers[key] = {**{k: msg.get(k) for k in ("master_id", "master_name", "event_name", "version", "port")},
                           "ip": ip, "url": f"http://{ip}:{msg.get('port', 8001)}", "last_seen": time.time(),
                           "self": msg["master_id"] == own}

    def list(self, max_age=10):
        now = time.time()
        live = [p for p in self.peers.values() if now - p["last_seen"] < max_age]
        non_loop = {p["master_id"] for p in live if not p["ip"].startswith("127.")}
        live = [p for p in live if not (p["ip"].startswith("127.") and p["master_id"] in non_loop)]
        return sorted([{**p, "age_s": round(now - p["last_seen"], 1)} for p in live],
                      key=lambda p: (p["master_name"] or "", p["ip"]))

    async def start(self):
        loop = asyncio.get_running_loop()
        try:
            sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM, socket.IPPROTO_UDP)
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            if hasattr(socket, "SO_REUSEPORT"):
                try:
                    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEPORT, 1)
                except OSError:
                    pass
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
            sock.bind(("", DISCOVERY_PORT))
            self.transport, _ = await loop.create_datagram_endpoint(lambda: _Proto(self), sock=sock)
        except OSError as exc:
            self.error = f"listen: {exc}"
            logger.warning("Discovery listener unavailable: %s", exc)
        self.task = asyncio.create_task(self._announce())

    async def _announce(self):
        out = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        out.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        out.setblocking(False)
        while True:
            beacon = self.get_beacon()
            if beacon:
                data = json.dumps({**beacon, "app": "talmtijd", "port": self.http_port}).encode()
                for target in ("255.255.255.255", "127.0.0.1"):
                    try:
                        out.sendto(data, (target, DISCOVERY_PORT))
                    except OSError as exc:
                        self.error = f"broadcast: {exc}"
            await asyncio.sleep(2)

    def stop(self):
        if self.task:
            self.task.cancel()
        if self.transport:
            self.transport.close()
