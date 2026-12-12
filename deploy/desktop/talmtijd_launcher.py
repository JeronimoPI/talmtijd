"""Talmtijd desktop launcher (Windows / macOS / Linux).

Starts the local Talmtijd server (file storage, no MongoDB needed) and opens the UI in a
Chrome/Edge app window (Master) or full-screen kiosk (Client).

  Talmtijd                       start (role chosen on first run in the UI)
  Talmtijd --kiosk               force full-screen kiosk
  Talmtijd --no-browser          server only
  Talmtijd --install-autostart   start automatically at login
  Talmtijd --remove-autostart
  Talmtijd --reset-role          show the Master/Client choice again
"""
import argparse
import json
import os
import platform
import shutil
import subprocess
import sys
import threading
import time
import urllib.request
import webbrowser
from pathlib import Path

APP = "Talmtijd"
SYSTEM = platform.system()


def data_dir() -> Path:
    if SYSTEM == "Windows":
        base = Path(os.environ.get("APPDATA", Path.home()))
    elif SYSTEM == "Darwin":
        base = Path.home() / "Library" / "Application Support"
    else:
        base = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local" / "share"))
    d = base / APP
    d.mkdir(parents=True, exist_ok=True)
    return d


def bundle_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent))
    return Path(__file__).resolve().parents[2]


def static_dir() -> Path:
    b = bundle_dir()
    for cand in (b / "frontend", b / "frontend" / "build"):
        if (cand / "index.html").exists():
            return cand
    return b / "frontend" / "build"


def stored_role(ddir: Path) -> str:
    f = ddir / "talmtijd-data.json"
    try:
        for doc in json.loads(f.read_text("utf-8")).get("settings", []):
            if doc.get("id") == "master":
                return doc.get("device_role", "")
    except (OSError, ValueError):
        pass
    return ""


def reset_role(ddir: Path):
    f = ddir / "talmtijd-data.json"
    if f.exists():
        data = json.loads(f.read_text("utf-8"))
        for doc in data.get("settings", []):
            doc.pop("device_role", None)
        f.write_text(json.dumps(data), "utf-8")
    shutil.rmtree(ddir / "browser", ignore_errors=True)  # clears the stored role in the UI


def find_browser():
    cands = []
    if SYSTEM == "Windows":
        for env in ("PROGRAMFILES(X86)", "PROGRAMFILES", "LOCALAPPDATA"):
            root = os.environ.get(env)
            if root:
                cands += [Path(root) / "Microsoft/Edge/Application/msedge.exe", Path(root) / "Google/Chrome/Application/chrome.exe"]
    elif SYSTEM == "Darwin":
        cands = [Path("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"),
                 Path("/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge"),
                 Path("/Applications/Chromium.app/Contents/MacOS/Chromium")]
    else:
        cands = [Path(p) for p in (shutil.which("chromium") or "", shutil.which("chromium-browser") or "", shutil.which("google-chrome") or "") if p]
    return next((str(c) for c in cands if c.exists()), None)


def open_ui(url: str, kiosk: bool, ddir: Path):
    browser = find_browser()
    if not browser:
        webbrowser.open(url)
        return None
    args = [browser, f"--user-data-dir={ddir / 'browser'}", "--no-first-run", "--noerrdialogs",
            "--disable-session-crashed-bubble", "--disable-features=Translate", "--autoplay-policy=no-user-gesture-required"]
    args += ["--kiosk", url] if kiosk else [f"--app={url}", "--start-maximized"]
    return subprocess.Popen(args)


def healthy(port: int) -> bool:
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/health", timeout=1) as r:
            return r.status == 200
    except OSError:
        return False


def start_server(port: int, ddir: Path, role: str):
    os.environ.update({
        "STORAGE": "file", "DATA_DIR": str(ddir), "UPLOAD_DIR": str(ddir / "uploads"), "LOG_DIR": str(ddir / "logs"),
        "STATIC_DIR": str(static_dir()), "CORS_ORIGINS": "*", "PORT": str(port),
        "DEFAULT_DEVICE_ROLE": "unset", "STREAMDECK_ENABLED": "0" if role == "client" else "1",
    })
    backend = bundle_dir() / "backend"
    if backend.exists():
        sys.path.insert(0, str(backend))
    import uvicorn
    from server import app  # noqa: E402

    server = uvicorn.Server(uvicorn.Config(app, host="0.0.0.0", port=port, log_level="info", ws="websockets"))
    threading.Thread(target=server.run, daemon=True).start()
    return server


def autostart(enable: bool):
    exe = sys.executable if getattr(sys, "frozen", False) else f'"{sys.executable}" "{Path(__file__).resolve()}"'
    if SYSTEM == "Windows":
        import winreg

        key = winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Run", 0, winreg.KEY_SET_VALUE)
        if enable:
            winreg.SetValueEx(key, APP, 0, winreg.REG_SZ, f'"{exe}"' if getattr(sys, "frozen", False) else exe)
        else:
            try:
                winreg.DeleteValue(key, APP)
            except FileNotFoundError:
                pass
    elif SYSTEM == "Darwin":
        plist = Path.home() / "Library/LaunchAgents/be.atletiekevents.talmtijd.plist"
        if enable:
            prog = sys.executable if getattr(sys, "frozen", False) else sys.executable
            extra = "" if getattr(sys, "frozen", False) else f"<string>{Path(__file__).resolve()}</string>"
            plist.parent.mkdir(parents=True, exist_ok=True)
            plist.write_text(f"""<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
<key>Label</key><string>be.atletiekevents.talmtijd</string>
<key>ProgramArguments</key><array><string>{prog}</string>{extra}</array>
<key>RunAtLoad</key><true/>
</dict></plist>
""")
        else:
            plist.unlink(missing_ok=True)
    else:
        desktop = Path.home() / ".config/autostart/talmtijd.desktop"
        if enable:
            desktop.parent.mkdir(parents=True, exist_ok=True)
            desktop.write_text(f"[Desktop Entry]\nType=Application\nName={APP}\nExec={exe}\n")
        else:
            desktop.unlink(missing_ok=True)
    print(f"Autostart {'enabled' if enable else 'removed'}")


def main():
    ap = argparse.ArgumentParser(prog=APP)
    ap.add_argument("--port", type=int, default=8001)
    ap.add_argument("--kiosk", action="store_true")
    ap.add_argument("--no-browser", action="store_true")
    ap.add_argument("--install-autostart", action="store_true")
    ap.add_argument("--remove-autostart", action="store_true")
    ap.add_argument("--reset-role", action="store_true")
    a = ap.parse_args()
    ddir = data_dir()

    if a.install_autostart or a.remove_autostart:
        autostart(a.install_autostart)
        return
    if a.reset_role:
        reset_role(ddir)

    role = stored_role(ddir)
    if not healthy(a.port):
        start_server(a.port, ddir, role)
        for _ in range(100):
            if healthy(a.port):
                break
            time.sleep(0.1)
        else:
            print("Talmtijd server failed to start; see", ddir / "logs")
            sys.exit(1)
    print(f"Talmtijd running on http://localhost:{a.port} (data: {ddir}, role: {role or 'not chosen'})")
    if not a.no_browser:
        path = "/display" if role == "client" else "/master" if role == "master" else "/"
        proc = open_ui(f"http://localhost:{a.port}{path}", a.kiosk or role == "client", ddir)
        if proc and role == "client":  # keep the kiosk alive
            threading.Thread(target=lambda: [proc.wait(), time.sleep(2), open_ui(f"http://localhost:{a.port}/display", True, ddir)], daemon=True).start()
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
