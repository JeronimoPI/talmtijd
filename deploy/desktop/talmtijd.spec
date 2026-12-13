# PyInstaller spec – builds a one-folder Talmtijd app for Windows and macOS.
# Run from repo root: pyinstaller deploy/desktop/talmtijd.spec
import os
import sys
from pathlib import Path

ROOT = Path(os.getcwd())
BACKEND = ROOT / "backend"
FRONT = ROOT / "frontend" / "build"
IS_MAC = sys.platform == "darwin"

datas = [(str(FRONT), "frontend"), (str(BACKEND / "elgato_plugin"), "elgato_plugin")]
binaries = []
# HID library for Stream Deck (downloaded by the build scripts into deploy/desktop/lib)
libdir = ROOT / "deploy" / "desktop" / "lib"
if libdir.exists():
    binaries += [(str(p), ".") for p in libdir.iterdir() if p.suffix in (".dll", ".dylib")]

hidden = [
    "server", "filestore", "discovery", "diagnostics", "streamdeck_service", "registry", "network", "updates", "decks", "satellite", "hub_client", "make_elgato_plugin", "websockets",
    "uvicorn.logging", "uvicorn.loops.auto", "uvicorn.protocols.http.auto", "uvicorn.protocols.http.h11_impl",
    "uvicorn.protocols.websockets.auto", "uvicorn.protocols.websockets.websockets_impl", "uvicorn.lifespan.on",
    "StreamDeck.Transport.LibUSBHIDAPI", "multipart", "psutil",
]

a = Analysis(
    [str(ROOT / "deploy" / "desktop" / "talmtijd_launcher.py")],
    pathex=[str(BACKEND)],
    binaries=binaries,
    datas=datas,
    hiddenimports=hidden,
    excludes=["motor", "pymongo", "tkinter", "httptools", "uvloop", "watchfiles"],  # h11 + websockets + asyncio only
)
pyz = PYZ(a.pure)
icon = str(ROOT / "deploy" / "desktop" / ("talmtijd.icns" if IS_MAC else "talmtijd.ico"))
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="Talmtijd", console=False,
          icon=icon if Path(icon).exists() else None)
coll = COLLECT(exe, a.binaries, a.datas, name="Talmtijd")
if IS_MAC:
    app = BUNDLE(coll, name="Talmtijd.app", icon=icon if Path(icon).exists() else None,
                 bundle_identifier="be.atletiekevents.talmtijd",
                 info_plist={"NSHighResolutionCapable": True, "LSMinimumSystemVersion": os.environ.get("MACOSX_DEPLOYMENT_TARGET", "11.0"), "LSUIElement": False,
                             "NSLocalNetworkUsageDescription": "Talmtijd verbindt Master en schermen op het lokale netwerk."})
