"""Diagnostics: in-memory log ring buffer, rotating log file and system health."""
import logging
import os
import platform
import re
import socket
import time
from collections import deque
from datetime import datetime, timezone
from logging.handlers import RotatingFileHandler
from pathlib import Path

import psutil

STARTED = time.time()
LOG_BUFFER = deque(maxlen=1500)
COMMANDS = deque(maxlen=100)


SECRET_RE = re.compile(r"((?:token|key|agent_key|pin)=)[^&\s\"']+", re.I)


class RedactFilter(logging.Filter):
    """Strip credentials (e.g. WS query strings) from every log record."""

    def filter(self, record):
        try:
            msg = record.getMessage()
        except Exception:
            return True
        red = SECRET_RE.sub(r"\1***", msg)
        if red != msg:
            record.msg, record.args = red, ()
        return True


class RingHandler(logging.Handler):
    def emit(self, record):
        try:
            LOG_BUFFER.append({"ts": datetime.fromtimestamp(record.created, timezone.utc).isoformat(), "level": record.levelname,
                               "logger": "uvicorn" if record.name == "uvicorn.error" else record.name, "message": record.getMessage()[:1000]})
        except Exception:
            pass


def setup_logging(log_dir: Path):
    fmt = logging.Formatter("%(asctime)s - %(name)s - %(levelname)s - %(message)s")
    root = logging.getLogger()
    root.setLevel(logging.INFO)
    if not any(isinstance(h, RingHandler) for h in root.handlers):
        ring = RingHandler()
        root.addHandler(ring)
        logging.getLogger("uvicorn.error").addHandler(ring)
        try:
            log_dir.mkdir(parents=True, exist_ok=True)
            fh = RotatingFileHandler(log_dir / "talmtijd.log", maxBytes=2_000_000, backupCount=5, encoding="utf-8")
            fh.setFormatter(fmt)
            root.addHandler(fh)
        except OSError:
            pass
        if not any(isinstance(h, logging.StreamHandler) and not isinstance(h, RotatingFileHandler) for h in root.handlers if not isinstance(h, RingHandler)):
            sh = logging.StreamHandler()
            sh.setFormatter(fmt)
            root.addHandler(sh)
    redact = RedactFilter()
    for h in root.handlers:
        h.addFilter(redact)
    for name in ("uvicorn.error", "uvicorn", "uvicorn.access"):
        logging.getLogger(name).addFilter(redact)
        for h in logging.getLogger(name).handlers:
            h.addFilter(redact)
    for name in ("uvicorn.access",):
        logging.getLogger(name).setLevel(logging.WARNING)


def record_command(cmd, seconds, source):
    COMMANDS.appendleft({"ts": datetime.now(timezone.utc).isoformat(), "command": cmd, "seconds": seconds, "source": source})


def cpu_temp():
    try:
        temps = psutil.sensors_temperatures() if hasattr(psutil, "sensors_temperatures") else {}
        for key in ("cpu_thermal", "coretemp", "k10temp", "soc_thermal"):
            if temps.get(key):
                return round(temps[key][0].current, 1)
        for entries in temps.values():
            if entries:
                return round(entries[0].current, 1)
    except Exception:
        pass
    p = Path("/sys/class/thermal/thermal_zone0/temp")
    if p.exists():
        try:
            return round(int(p.read_text().strip()) / 1000, 1)
        except ValueError:
            pass
    return None


def system_info(data_dir: str):
    vm = psutil.virtual_memory()
    try:
        disk = psutil.disk_usage(data_dir)
        disk_info = {"total_gb": round(disk.total / 1e9, 1), "used_pct": disk.percent}
    except OSError:
        disk_info = None
    try:
        load = [round(x, 2) for x in os.getloadavg()]
    except (OSError, AttributeError):
        load = None
    proc = psutil.Process()
    model = ""
    mp = Path("/proc/device-tree/model")
    if mp.exists():
        model = mp.read_text(errors="ignore").strip("\x00\n ")
    return {
        "hostname": socket.gethostname(), "platform": f"{platform.system()} {platform.release()}", "machine": platform.machine(),
        "model": model, "python": platform.python_version(), "cpu_count": psutil.cpu_count(), "cpu_pct": psutil.cpu_percent(interval=None),
        "load_avg": load, "mem_total_mb": round(vm.total / 1e6), "mem_used_pct": vm.percent, "disk": disk_info,
        "cpu_temp_c": cpu_temp(), "system_uptime_s": int(time.time() - psutil.boot_time()), "process_uptime_s": int(time.time() - STARTED),
        "process_mem_mb": round(proc.memory_info().rss / 1e6, 1),
    }


def display_issues(d):
    issues = []
    if not d.get("online"):
        issues.append("offline")
        return issues
    if (d.get("render_lag_ms") or 0) > 8000:
        issues.append("frozen")
    if (d.get("sync_accuracy_ms") or 0) > 100:
        issues.append("sync")
    if (d.get("latency_ms") or 0) > 200:
        issues.append("latency")
    last = d.get("last_contact")
    if last and (datetime.now(timezone.utc) - datetime.fromisoformat(last)).total_seconds() > 10:
        issues.append("stale")
    return issues
