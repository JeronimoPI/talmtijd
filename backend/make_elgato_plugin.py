"""Builds the optional official Elgato Stream Deck plugin (.streamDeckPlugin = zip) from backend/elgato_plugin."""
import io
import json
import zipfile
from pathlib import Path

from PIL import Image, ImageDraw

from streamdeck_service import render_key

SRC = Path(__file__).parent / "elgato_plugin"
UUID = "be.atletiekevents.talmtijd"
ACTIONS = [  # (suffix, name, tooltip, icon, label)
    ("toggle", "Start / Pauze", "Start, pauzeer of hervat de klok", "play", "START"),
    ("reset", "Reset", "Klok terug naar de gekozen tijd", "reset", "RESET"),
    ("restart", "Herstart", "Opnieuw starten vanaf de gekozen tijd", "restart", "HERSTART"),
    ("stop", "Stop", "Klok stoppen", "stop", "STOP"),
    ("adjust", "Tijd + / -", "Seconden erbij of eraf (instelling: seconden, negatief = eraf)", "plus", "+10"),
    ("preset", "Tijd kiezen", "Kies een vaste tijd (instelling: seconden)", None, "1:00"),
    ("blackout", "Zwart scherm", "Zwart scherm aan/uit", "blackout", "ZWART"),
    ("time", "Resterende tijd", "Toont de live resterende tijd van de Master", None, "0:00"),
]


def _png(img, size):
    buf = io.BytesIO()
    img.resize((size, size)).save(buf, "PNG")
    return buf.getvalue()


def manifest():
    return {
        "Name": "Talmtijd", "Version": "1.0.0.0", "Author": "Atletiek Events", "Description": "Bedien de Talmtijd-countdown op het lokale netwerk.",
        "UUID": UUID, "Icon": "imgs/plugin", "CategoryIcon": "imgs/plugin", "Category": "Talmtijd", "CodePath": "plugin.html",
        "PropertyInspectorPath": "pi.html", "SDKVersion": 2, "Software": {"MinimumVersion": "6.0"},
        "OS": [{"Platform": "mac", "MinimumVersion": "10.15"}, {"Platform": "windows", "MinimumVersion": "10"}],
        "Actions": [{"UUID": f"{UUID}.{a}", "Name": n, "Tooltip": tip, "Icon": f"imgs/{a}", "States": [{"Image": f"imgs/{a}"}],
                     "Controllers": ["Keypad"]} for a, n, tip, _, _ in ACTIONS],
    }


def build_plugin() -> bytes:
    buf = io.BytesIO()
    root = f"{UUID}.sdPlugin"
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr(f"{root}/manifest.json", json.dumps(manifest(), indent=2))
        for f in SRC.iterdir():
            z.write(f, f"{root}/{f.name}")
        logo = Image.new("RGB", (144, 144), "#0B1528")
        ImageDraw.Draw(logo).rectangle([20, 100, 124, 112], fill="#FF5E1A")
        ImageDraw.Draw(logo).text((72, 60), "TT", fill="#FFFFFF", anchor="mm")
        z.writestr(f"{root}/imgs/plugin.png", _png(logo, 28))
        z.writestr(f"{root}/imgs/plugin@2x.png", _png(logo, 56))
        for a, _, _, icon, label in ACTIONS:
            img = render_key((144, 144), label, "#0B1528", "#FFFFFF", icon)
            z.writestr(f"{root}/imgs/{a}.png", _png(img, 72))
            z.writestr(f"{root}/imgs/{a}@2x.png", _png(img, 144))
    return buf.getvalue()


if __name__ == "__main__":
    out = Path("dist") / f"{UUID}.streamDeckPlugin"
    out.parent.mkdir(exist_ok=True)
    out.write_bytes(build_plugin())
    print("written", out)
