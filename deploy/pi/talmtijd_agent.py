#!/usr/bin/env python3
"""Talmtijd device agent + watchdog (Raspberry Pi / Linux), stdlib only. Runs as root via systemd.

Listens on 127.0.0.1:8090 (local only). The kiosk page sends a heartbeat every 2 s.
- No heartbeat for HEARTBEAT_TIMEOUT s  -> restart the kiosk browser
- MAX_KIOSK_RESTARTS restarts within 10 min without recovery -> reboot the device (if REBOOT_ON_FAIL=1)
Remote actions from the Master (relayed by the display page): restart-kiosk, reboot. Requires X-Agent-Key.
"""
import json
import os
import socket
import subprocess
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

VERSION = "1.0.0"
CONF = Path(os.environ.get("AGENT_CONF", "/etc/talmtijd/agent.conf"))
cfg = {"KEY": "", "PORT": "8090", "HEARTBEAT_TIMEOUT": "20", "BOOT_GRACE": "90", "MAX_KIOSK_RESTARTS": "3", "REBOOT_ON_FAIL": "1",
       "KIOSK_PATTERN": "talmtijd-chromium"}
if CONF.exists():
    for line in CONF.read_text().splitlines():
        if "=" in line and not line.strip().startswith("#"):
            k, v = line.split("=", 1)
            cfg[k.strip()] = v.strip().strip('"')

state = {"last_heartbeat": 0.0, "kiosk_restarts": [], "started": time.time(), "events": []}


def log(msg):
    state["events"] = (state["events"] + [{"ts": time.time(), "msg": msg}])[-50:]
    print(time.strftime("%H:%M:%S"), msg, flush=True)


def temperature():
    try:
        return round(int(Path("/sys/class/thermal/thermal_zone0/temp").read_text()) / 1000, 1)
    except (OSError, ValueError):
        return None


def sys_uptime():
    try:
        return int(float(Path("/proc/uptime").read_text().split()[0]))
    except (OSError, ValueError):
        return None


def restart_kiosk(reason):
    log(f"restart kiosk: {reason}")
    state["kiosk_restarts"].append(time.time())
    subprocess.run(["pkill", "-f", cfg["KIOSK_PATTERN"]], check=False)  # kiosk.sh loop relaunches Chromium


def reboot(reason):
    log(f"reboot: {reason}")
    subprocess.Popen(["/bin/sh", "-c", "sleep 2; systemctl reboot"])


def watchdog():
    while True:
        time.sleep(5)
        now = time.time()
        if now - state["started"] < int(cfg["BOOT_GRACE"]) or not state["last_heartbeat"]:
            continue  # watchdog arms after the first heartbeat
        if now - state["last_heartbeat"] > int(cfg["HEARTBEAT_TIMEOUT"]):
            state["kiosk_restarts"] = [t for t in state["kiosk_restarts"] if now - t < 600]
            if len(state["kiosk_restarts"]) >= int(cfg["MAX_KIOSK_RESTARTS"]) and cfg["REBOOT_ON_FAIL"] == "1":
                state["kiosk_restarts"].clear()
                reboot("kiosk did not recover")
            else:
                restart_kiosk(f"no heartbeat for {int(now - state['last_heartbeat'])}s")
            state["last_heartbeat"] = now  # give the browser time to come back


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _cors(self):
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Headers", "Content-Type, X-Agent-Key")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Private-Network", "true")

    def _json(self, code, data):
        body = json.dumps(data).encode()
        self.send_response(code)
        self._cors()
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_OPTIONS(self):
        self.send_response(204)
        self._cors()
        self.end_headers()

    def _authed(self):
        return cfg["KEY"] and self.headers.get("X-Agent-Key") == cfg["KEY"]

    def info(self):
        return {"agent": True, "agent_version": VERSION, "hostname": socket.gethostname(), "temperature": temperature(),
                "system_uptime_s": sys_uptime(), "kiosk_restarts_10m": len([t for t in state["kiosk_restarts"] if time.time() - t < 600])}

    def do_GET(self):
        if self.path.startswith("/info"):
            return self._json(200, self.info())
        self._json(404, {"error": "not found"})

    def do_POST(self):
        if not self._authed():
            return self._json(403, {"error": "forbidden"})
        if self.path.startswith("/heartbeat"):
            state["last_heartbeat"] = time.time()
            return self._json(200, self.info())
        if self.path.startswith("/restart-kiosk"):
            threading.Timer(1, restart_kiosk, args=("requested by Master",)).start()
            return self._json(200, {"ok": True})
        if self.path.startswith("/reboot"):
            reboot("requested by Master")
            return self._json(200, {"ok": True})
        self._json(404, {"error": "not found"})


if __name__ == "__main__":
    threading.Thread(target=watchdog, daemon=True).start()
    log(f"agent {VERSION} on 127.0.0.1:{cfg['PORT']}")
    ThreadingHTTPServer(("127.0.0.1", int(cfg["PORT"])), Handler).serve_forever()
