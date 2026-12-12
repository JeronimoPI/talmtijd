#!/usr/bin/env python3
"""Build an offline Talmtijd update package (.zip) for Masters.

  python deploy/make_update_package.py [--build] [--wheels] [--notes "Wat is nieuw"] [--root .] [--out dist]

--build   run `yarn build` (REACT_APP_BACKEND_URL empty = same origin) first
--wheels  include Python wheels for offline dependency install (download for the Pi's platform:
          add --platform manylinux2014_aarch64 via PIP_PLATFORM env when building on another machine)
"""
import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile
from datetime import datetime, timezone
from pathlib import Path

EXCLUDE_DIRS = {"__pycache__", "tests", "uploads", "logs", "venv", ".pytest_cache"}
EXCLUDE_FILES = {".env", "talmtijd-data.json"}


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def copy_tree(src: Path, dst: Path):
    for path in src.rglob("*"):
        rel = path.relative_to(src)
        if any(part in EXCLUDE_DIRS for part in rel.parts) or path.name in EXCLUDE_FILES or path.suffix in (".pyc", ".log"):
            continue
        target = dst / rel
        if path.is_dir():
            target.mkdir(parents=True, exist_ok=True)
        else:
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(path, target)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=str(Path(__file__).resolve().parents[1]))
    ap.add_argument("--out", default="dist")
    ap.add_argument("--notes", default="")
    ap.add_argument("--build", action="store_true")
    ap.add_argument("--wheels", action="store_true")
    a = ap.parse_args()
    root = Path(a.root).resolve()
    version = re.search(r'^VERSION = "([^"]+)"', (root / "backend" / "server.py").read_text(), re.M).group(1)

    if a.build:
        subprocess.run("yarn build", shell=True, cwd=root / "frontend", check=True, env={**os.environ, "REACT_APP_BACKEND_URL": ""})
    build = root / "frontend" / "build"
    if not (build / "index.html").exists():
        raise SystemExit("frontend/build missing – run with --build")
    subprocess.run([sys.executable, str(root / "deploy" / "offline_assets.py"), str(build)], check=True)

    with tempfile.TemporaryDirectory() as tmp:
        pkg = Path(tmp) / f"talmtijd-{version}"
        copy_tree(root / "backend", pkg / "backend")
        copy_tree(build, pkg / "frontend")
        if a.wheels:
            extra = ["--platform", os.environ["PIP_PLATFORM"], "--only-binary=:all:"] if os.environ.get("PIP_PLATFORM") else []
            subprocess.run(["pip", "download", "-d", str(pkg / "wheels"), "-r", str(pkg / "backend" / "requirements.txt"), *extra], check=True)
        files = {str(p.relative_to(pkg)).replace(os.sep, "/"): sha(p) for p in sorted(pkg.rglob("*")) if p.is_file()}
        manifest = {"app": "talmtijd", "version": version, "created": datetime.now(timezone.utc).isoformat(),
                    "notes": a.notes, "components": ["backend", "frontend"] + (["wheels"] if a.wheels else []), "files": files}
        (pkg / "manifest.json").write_text(json.dumps(manifest, indent=1))
        out = Path(a.out).resolve()
        out.mkdir(parents=True, exist_ok=True)
        zpath = out / f"talmtijd-update-{version}.zip"
        with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED) as z:
            for p in sorted(pkg.rglob("*")):
                if p.is_file():
                    z.write(p, str(p.relative_to(pkg)))
    print(f"Created {zpath} ({len(files)} files, version {version})")


if __name__ == "__main__":
    main()
