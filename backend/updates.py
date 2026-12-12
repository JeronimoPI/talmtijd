"""Offline update packages: validation, staging, backups and launching the detached updater."""
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import zipfile
from datetime import datetime, timezone
from pathlib import Path

VERSION_RE = re.compile(r"^\d+\.\d+\.\d+([.-][0-9A-Za-z]+)?$")


class UpdateError(Exception):
    pass


def _safe(name: str) -> bool:
    p = Path(name)
    return not p.is_absolute() and ".." not in p.parts and not name.startswith(("/", "\\"))


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def vtuple(v: str):
    return tuple(int(x) if x.isdigit() else 0 for x in re.split(r"[.-]", v)[:3])


class Updates:
    def __init__(self, data_dir: Path, version: str, port: int):
        self.base = Path(data_dir) / "updates"
        self.staged = self.base / "staged"
        self.backups = self.base / "backups"
        for d in (self.staged, self.backups):
            d.mkdir(parents=True, exist_ok=True)
        self.status_file = self.base / "status.json"
        self.history_file = self.base / "history.json"
        self.version = version
        self.root = os.environ.get("INSTALL_ROOT")
        self.restart_cmd = os.environ.get("RESTART_CMD")
        self.health_url = os.environ.get("HEALTH_URL", f"http://127.0.0.1:{port}/api/health")
        self.pip = os.environ.get("UPDATE_PIP")

    # ---------- info ----------
    def can_apply(self):
        if not self.root or not self.restart_cmd:
            return False, "not_configured"
        root = Path(self.root)
        if not (root / "backend").is_dir():
            return False, "install_root_invalid"
        if not os.access(root, os.W_OK) or not os.access(root / "backend", os.W_OK):
            return False, "install_root_readonly"
        return True, ""

    def _read(self, f: Path, default):
        try:
            return json.loads(f.read_text("utf-8"))
        except (OSError, ValueError):
            return default

    def status(self):
        return self._read(self.status_file, {"state": "idle"})

    def history(self):
        return self._read(self.history_file, [])[-30:][::-1]

    def list_staged(self):
        out = []
        for d in sorted(self.staged.iterdir()):
            m = self._read(d / "manifest.json", None)
            if m:
                out.append({**{k: m.get(k) for k in ("version", "created", "notes", "components")},
                            "files": len(m.get("files", {})), "newer": vtuple(m["version"]) > vtuple(self.version)})
        return out

    def list_backups(self):
        out = []
        for d in sorted(self.backups.iterdir(), reverse=True):
            m = self._read(d / "manifest.json", None)
            if m and (d / "backend").is_dir():
                out.append({"id": d.name, "version": m.get("version"), "created": m.get("created"),
                            "has_settings": (d / "settings.json").exists()})
        return out

    # ---------- staging ----------
    def stage(self, filename: str, data: bytes) -> dict:
        tmp = self.base / "_incoming"
        shutil.rmtree(tmp, ignore_errors=True)
        tmp.mkdir()
        try:
            self._extract(filename, data, tmp)
            root = tmp
            if not (root / "manifest.json").exists():  # allow one wrapping folder
                subs = [p for p in tmp.iterdir() if p.is_dir()]
                if len(subs) == 1 and (subs[0] / "manifest.json").exists():
                    root = subs[0]
            m = self._read(root / "manifest.json", None)
            if not m or m.get("app") != "talmtijd":
                raise UpdateError("not_talmtijd_package")
            ver = str(m.get("version", ""))
            if not VERSION_RE.match(ver):
                raise UpdateError("invalid_version")
            files = m.get("files") or {}
            if not files:
                raise UpdateError("manifest_no_files")
            for rel, digest in files.items():
                if not _safe(rel) or not rel.split("/")[0] in ("backend", "frontend", "wheels"):
                    raise UpdateError(f"bad_path:{rel}")
                p = root / rel
                if not p.is_file() or sha256(p) != digest:
                    raise UpdateError(f"checksum_mismatch:{rel}")
            server_py = root / "backend" / "server.py"
            if not server_py.exists() or f'VERSION = "{ver}"' not in server_py.read_text("utf-8", errors="ignore"):
                raise UpdateError("version_mismatch_server")
            dest = self.staged / ver
            shutil.rmtree(dest, ignore_errors=True)
            shutil.move(str(root), str(dest))
            return {**m, "files": len(files), "newer": vtuple(ver) > vtuple(self.version)}
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def _extract(self, filename: str, data: bytes, dest: Path):
        name = (filename or "").lower()
        if name.endswith(".zip"):
            with zipfile.ZipFile(io.BytesIO(data)) as z:
                for info in z.infolist():
                    if not _safe(info.filename):
                        raise UpdateError("unsafe_archive")
                z.extractall(dest)
        elif name.endswith((".tar.gz", ".tgz")):
            with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as t:
                members = t.getmembers()
                for mem in members:
                    if not _safe(mem.name) or not (mem.isfile() or mem.isdir()):
                        raise UpdateError("unsafe_archive")
                t.extractall(dest, members=members)
        else:
            raise UpdateError("unsupported_format")

    def delete_staged(self, version: str):
        if not VERSION_RE.match(version):
            raise UpdateError("invalid_version")
        shutil.rmtree(self.staged / version, ignore_errors=True)

    # ---------- apply / rollback ----------
    def new_backup_dir(self) -> Path:
        ts = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
        d = self.backups / f"{self.version}-{ts}"
        d.mkdir(parents=True, exist_ok=True)
        (d / "manifest.json").write_text(json.dumps({"app": "talmtijd", "version": self.version, "created": datetime.now(timezone.utc).isoformat()}))
        return d

    def spawn(self, mode: str, src: Path, expect: str, backup_dir: Path):
        if self.status().get("state") == "running":
            raise UpdateError("already_running")
        job = {"mode": mode, "src": str(src), "root": self.root, "backup_dir": str(backup_dir), "expect_version": expect,
               "prev_version": self.version, "restart_cmd": self.restart_cmd, "health_url": self.health_url,
               "status_file": str(self.status_file), "history_file": str(self.history_file), "pip": self.pip}
        job_file = self.base / "job.json"
        job_file.write_text(json.dumps(job))
        self.status_file.write_text(json.dumps({"state": "running", "step": "starting", "mode": mode, "target_version": expect,
                                                "started": datetime.now(timezone.utc).isoformat()}))
        updater = Path(__file__).with_name("updater.py")
        kwargs = {"start_new_session": True} if os.name != "nt" else {"creationflags": 0x00000008}
        log = open(self.base / "updater.log", "a")
        subprocess.Popen([sys.executable, str(updater), str(job_file)], stdout=log, stderr=log, stdin=subprocess.DEVNULL, close_fds=True, **kwargs)
