"""Detached Talmtijd updater (stdlib only). Survives the server restart it triggers.

Usage: python updater.py <job.json>
Steps: backup current install -> install new files -> restart -> health check (expected version)
       -> on failure automatically restore the backup and restart again.
"""
import json
import shutil
import subprocess
import sys
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

IGNORE = shutil.ignore_patterns("__pycache__", "*.pyc", ".env", "venv", "uploads", "logs", "tests", "*.log", "talmtijd-data.json")


def now():
    return datetime.now(timezone.utc).isoformat()


class Job:
    def __init__(self, path):
        self.j = json.loads(Path(path).read_text("utf-8"))
        self.status_file = Path(self.j["status_file"])
        self.history_file = Path(self.j["history_file"])
        self.started = now()

    def status(self, state, step, **extra):
        data = {"state": state, "step": step, "mode": self.j["mode"], "target_version": self.j["expect_version"],
                "from_version": self.j["prev_version"], "started": self.started, "updated": now(), **extra}
        self.status_file.write_text(json.dumps(data))
        print(now(), state, step, extra, flush=True)
        return data

    def history(self, entry):
        try:
            hist = json.loads(self.history_file.read_text("utf-8"))
        except (OSError, ValueError):
            hist = []
        hist.append(entry)
        self.history_file.write_text(json.dumps(hist[-100:]))


def snapshot(root: Path, dest: Path):
    for comp in ("backend", "frontend"):
        if (root / comp).is_dir():
            shutil.rmtree(dest / comp, ignore_errors=True)
            shutil.copytree(root / comp, dest / comp, ignore=IGNORE)


def install(src: Path, root: Path):
    if (src / "frontend").is_dir():
        tmp = root / "frontend.new"
        shutil.rmtree(tmp, ignore_errors=True)
        shutil.copytree(src / "frontend", tmp)
        shutil.rmtree(root / "frontend", ignore_errors=True)
        tmp.rename(root / "frontend")
    if (src / "backend").is_dir():
        shutil.copytree(src / "backend", root / "backend", dirs_exist_ok=True, ignore=IGNORE)


def restart(cmd: str):
    subprocess.run(cmd, shell=True, timeout=60, check=False)


def healthy(url: str, expect: str, timeout=90) -> bool:
    deadline = time.time() + timeout
    time.sleep(2)
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=2) as r:
                if json.loads(r.read().decode()).get("version") == expect:
                    return True
        except Exception:
            pass
        time.sleep(1)
    return False


def main():
    job = Job(sys.argv[1])
    j = job.j
    src, root, backup = Path(j["src"]), Path(j["root"]), Path(j["backup_dir"])
    time.sleep(1.5)  # let the API answer first
    try:
        job.status("running", "backup")
        snapshot(root, backup)
        job.status("running", "install")
        install(src, root)
        if j.get("pip") and (src / "wheels").is_dir() and (src / "backend" / "requirements.txt").exists():
            job.status("running", "dependencies")
            subprocess.run([j["pip"], "install", "--no-index", "--find-links", str(src / "wheels"), "-r",
                            str(src / "backend" / "requirements.txt")], check=False, timeout=600)
        job.status("running", "restart")
        restart(j["restart_cmd"])
        job.status("running", "health_check")
        if healthy(j["health_url"], j["expect_version"]):
            res = job.status("success", "done", backup_id=backup.name)
        else:
            job.status("running", "auto_rollback")
            install(backup, root)
            restart(j["restart_cmd"])
            ok = healthy(j["health_url"], j["prev_version"])
            res = job.status("rolled_back" if ok else "failed", "done", backup_id=backup.name,
                             error="health_check_failed" + ("" if ok else "_and_rollback_failed"))
    except Exception as exc:  # unexpected error: try to restore
        try:
            install(backup, root)
            restart(j["restart_cmd"])
        except Exception:
            pass
        res = job.status("failed", "error", error=str(exc)[:300], backup_id=backup.name)
    job.history({k: res.get(k) for k in ("state", "mode", "from_version", "target_version", "started", "updated", "error", "backup_id")})


if __name__ == "__main__":
    main()
