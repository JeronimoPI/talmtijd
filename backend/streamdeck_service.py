import asyncio
import logging
import threading
from contextlib import suppress
import time

from PIL import Image, ImageDraw, ImageFont

logger = logging.getLogger("streamdeck")

MODEL_BY_KEYS = {6: "mini", 15: "mk2", 32: "xl"}
ORANGE, NAVY, GREEN, YELLOW, RED = "#FF5E1A", "#0B1528", "#16A34A", "#FFD000", "#DC2626"


def _font(size):
    for path in ("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
                 "C:\\Windows\\Fonts\\arialbd.ttf",
                 "/System/Library/Fonts/Supplemental/Arial Bold.ttf"):
        try:
            return ImageFont.truetype(path, size)
        except OSError:
            continue
    return ImageFont.load_default(size=size)


def fmt_secs(ms):
    s = -(-int(ms) // 1000)
    return f"{s // 60}:{s % 60:02d}"


def key_visual(key, state, displays):
    """Returns (label, bg, fg, icon) for a key given live state."""
    action = key.get("action", "none")
    label = key.get("label", "")
    bg, fg, icon = key.get("bg", NAVY), key.get("fg", "#FFFFFF"), key.get("icon", "")
    status = state["status"]
    if action == "select" and int(key.get("value") or 0) * 1000 == state["duration_ms"]:
        bg = ORANGE
    elif action in ("start", "toggle") and status == "running":
        bg = GREEN
    elif action in ("pause", "toggle") and status == "paused":
        bg, fg = YELLOW, NAVY
    elif action in ("blackout", "blackout_toggle") and state["blackout"]:
        bg = RED
    elif action in ("group_blackout", "group_blackout_toggle", "group_show"):
        if (state.get("group_blackout") or {}).get(str(key.get("value") or "")):
            bg = RED if action != "group_show" else bg
        icon = icon or "blackout"
    elif action == "timer_display":
        label = fmt_secs(state["remaining_ms"])
        if status == "finished" or state["remaining_ms"] <= 0:
            bg = RED
        elif status == "running":
            bg = GREEN
        elif status == "paused":
            bg, fg = YELLOW, NAVY
    elif action == "status_displays":
        online, total = displays
        label = f"{online}/{total}"
        bg = GREEN if total and online == total else (RED if total else NAVY)
    return label, bg, fg, icon


def render_key(size, label, bg, fg, icon):
    w, h = size
    img = Image.new("RGB", (w, h), bg)
    d = ImageDraw.Draw(img)
    cx, cy = w // 2, h // 2
    top = cy if not label else int(h * 0.38)
    r = int(min(w, h) * 0.18)
    if icon == "play":
        d.polygon([(cx - r, top - r), (cx - r, top + r), (cx + r, top)], fill=fg)
    elif icon == "pause":
        d.rectangle([cx - r, top - r, cx - r // 3, top + r], fill=fg)
        d.rectangle([cx + r // 3, top - r, cx + r, top + r], fill=fg)
    elif icon == "stop":
        d.rectangle([cx - r, top - r, cx + r, top + r], fill=fg)
    elif icon in ("reset", "restart"):
        d.arc([cx - r, top - r, cx + r, top + r], 40, 330, fill=fg, width=max(3, r // 4))
    elif icon == "plus":
        d.rectangle([cx - r, top - 2, cx + r, top + 2], fill=fg)
        d.rectangle([cx - 2, top - r, cx + 2, top + r], fill=fg)
    elif icon == "minus":
        d.rectangle([cx - r, top - 2, cx + r, top + 2], fill=fg)
    elif icon == "blackout":
        d.rectangle([cx - r, top - r, cx + r, top + r], outline=fg, width=3)
        d.line([cx - r, top + r, cx + r, top - r], fill=fg, width=3)
    if label:
        size_px = int(h * (0.28 if icon else 0.34))
        font = _font(size_px)
        while d.textlength(label, font=font) > w * 0.92 and size_px > 8:
            size_px -= 2
            font = _font(size_px)
        y = int(h * 0.78) if icon else cy
        d.text((cx, y), label, fill=fg, font=font, anchor="mm")
    return img


CONFLICT_APPS = (("stream deck", "Elgato Stream Deck"), ("streamdeck", "Elgato Stream Deck"), ("companion", "Bitfocus Companion"),
                 ("satellite", "Companion Satellite"))


def classify(exc) -> str:
    """Map a HID/USB exception to a diagnostic category."""
    m = str(exc).lower()
    if isinstance(exc, ImportError) or "no suitable" in m or "hid backend" in m or "library" in m:
        return "hid_library_missing"
    if "permission" in m or "access denied" in m or "eacces" in m or "not permitted" in m:
        return "usb_permission_denied"
    if "busy" in m or "in use" in m or "exclusive" in m or "could not open" in m or "unable to open" in m:
        return "device_in_use"
    return "init_failed"


def conflicting_apps():
    """Other software that may hold the Stream Deck (never terminated automatically)."""
    try:
        import psutil
        names = {(p.info.get("name") or "") for p in psutil.process_iter(["name"])}
    except Exception:
        return []
    found = set()
    for n in names:
        low = n.lower()
        for needle, label in CONFLICT_APPS:
            if needle in low and "talmtijd" not in low:
                found.add(f"{label} ({n})")
    return sorted(found)


class StreamDeckService:
    def __init__(self, loop, get_state, get_layouts, get_display_counts, run_command,
                 visuals_for=None, on_key_event=None, on_devices=None, host=""):
        # visuals_for / on_key_event / on_devices: used by the network Hub (rendering + key handling done by the Registry)
        self.visuals_for, self.on_key_event, self.on_devices, self.host = visuals_for, on_key_event, on_devices, host
        self.open_errors = {}  # device path -> {category, message, ...}
        self.identify = {}  # serial -> until (time.time())
        self._rescan = threading.Event()
        self.loop = loop
        self.get_state = get_state
        self.get_layouts = get_layouts
        self.get_display_counts = get_display_counts
        self.run_command = run_command
        self.decks = {}  # serial -> dict(deck, model, page, cache, pressed)
        self.available = False
        self.error = ""
        self._stop = threading.Event()
        self._lock = threading.Lock()

    def start(self):
        threading.Thread(target=self._run, daemon=True, name="streamdeck").start()

    def stop(self):
        self._stop.set()

    def status(self):
        with self._lock:
            devices = [{"serial": s, "model": e["model"], "deck_type": e["type"], "keys": e["deck"].key_count(), "page": e["page"],
                        **e["info"], "last_io": e.get("last_io"), "status": "operational"} for s, e in self.decks.items()]
        diag = "operational" if devices else ("hid_library_missing" if not self.available else
                                              next((x["category"] for x in self.open_errors.values()), "no_device"))
        return {"available": self.available, "error": self.error, "devices": devices, "failed": list(self.open_errors.values()),
                "diagnosis": diag, "conflicts": conflicting_apps() if diag != "operational" or self.open_errors else [],
                "host": self.host, "connection": "usb"}

    def scan(self, timeout=3.0):
        self._rescan.set()
        end = time.time() + timeout
        while self._rescan.is_set() and time.time() < end:
            time.sleep(0.05)
        return self.status()

    def device_info(self, deck):
        info = {"path": "", "vendor_id": None, "product_id": None, "firmware": None, "rows_cols": None}
        for k, fn in (("path", "id"), ("vendor_id", "vendor_id"), ("product_id", "product_id"),
                      ("firmware", "get_firmware_version"), ("rows_cols", "key_layout")):
            try:
                info[k] = getattr(deck, fn)()
            except Exception:
                pass
        if isinstance(info["vendor_id"], int):
            info["vendor_id"], info["product_id"] = f"0x{info['vendor_id']:04x}", f"0x{info['product_id']:04x}"
        return info

    def _layout_for(self, model):
        return self.get_layouts().get(model) or {"pages": [{"keys": []}], "brightness": 60}

    def _run(self):
        try:
            from StreamDeck.DeviceManager import DeviceManager
        except Exception as exc:  # library missing
            self.error = f"library: {exc}"
            self._rescan.clear()
            return
        last_scan = 0.0
        while not self._stop.is_set():
            if time.time() - last_scan > 2 or self._rescan.is_set():
                last_scan = time.time()
                try:
                    found = DeviceManager().enumerate()
                    self.available, self.error = True, ""
                    self._sync_devices(found)
                except Exception as exc:
                    self.available, self.error = False, str(exc)
                self._rescan.clear()
            self._render_all()
            time.sleep(0.2)

    def _sync_devices(self, found):
        serials, errors, changed = set(), {}, False
        for deck in found:
            path = ""
            try:
                path = deck.id()
                if not deck.is_visual():
                    errors[path] = {"category": "unsupported_device", "message": f"{deck.deck_type()} has no buttons", "path": path}
                    continue
                if not deck.is_open():
                    deck.open()
                serial = deck.get_serial_number()
                serials.add(serial)
                if serial in self.decks:
                    continue
                deck.reset()
                model = MODEL_BY_KEYS.get(deck.key_count(), "mk2")
                entry = {"deck": deck, "model": model, "type": deck.deck_type(), "page": 0, "cache": {}, "pressed": {}, "brightness": None,
                         "serial": serial, "info": {**self.device_info(deck), "connected_at": time.time()}, "last_io": time.time()}
                deck.set_key_callback(lambda d, k, s, e=entry: self._on_key(e, k, s))
                with self._lock:
                    self.decks[serial] = entry
                changed = True
                logger.info("Stream Deck connected: %s %s", entry["type"], serial)
            except Exception as exc:
                errors[path or str(len(errors))] = {"category": classify(exc), "message": str(exc)[:200], "path": path}
                logger.warning("Stream Deck open failed (%s): %s", classify(exc), exc)
        self.open_errors = errors
        for serial in list(self.decks):
            entry = self.decks[serial]
            alive = serial in serials
            try:
                alive = alive and entry["deck"].connected()
            except Exception:
                alive = False
            if not alive:
                with self._lock:
                    self.decks.pop(serial, None)
                changed = True
                with suppress(Exception):
                    entry["deck"].close()
                logger.info("Stream Deck disconnected: %s", serial)
        if changed and self.on_devices:
            self.on_devices()

    def _key(self, entry, idx):
        pages = self._layout_for(entry["model"]).get("pages") or [{"keys": []}]
        page = pages[min(entry["page"], len(pages) - 1)]
        keys = page.get("keys", [])
        return keys[idx] if idx < len(keys) else {"action": "none"}

    def _on_key(self, entry, idx, pressed):
        entry["last_io"] = time.time()
        if self.on_key_event:
            self.on_key_event(entry["serial"], idx, pressed)
            return
        if pressed:
            entry["pressed"][idx] = time.time()
            return
        start = entry["pressed"].pop(idx, time.time())
        key = self._key(entry, idx)
        long_ms = self._layout_for(entry["model"]).get("long_press_ms", 600)
        is_long = (time.time() - start) * 1000 >= long_ms and key.get("long_action", "none") != "none"
        action = key.get("long_action") if is_long else key.get("action", "none")
        value = key.get("long_value") if is_long else key.get("value")
        pages = self._layout_for(entry["model"]).get("pages") or []
        if action == "page_next":
            entry["page"] = (entry["page"] + 1) % max(1, len(pages))
        elif action == "page_prev":
            entry["page"] = (entry["page"] - 1) % max(1, len(pages))
        elif action == "page_goto":
            entry["page"] = max(0, min(int(value or 0), len(pages) - 1))
        elif action not in ("none", "timer_display", "status_displays", None):
            asyncio.run_coroutine_threadsafe(self.run_command(action, value, "streamdeck"), self.loop)
        entry["cache"].clear() if action and action.startswith("page") else None

    def _render_all(self):
        if not self.decks:
            return
        state = self.get_state() if not self.visuals_for else None
        counts = self.get_display_counts() if not self.visuals_for else None
        for entry in list(self.decks.values()):
            deck = entry["deck"]
            try:
                ident = self.identify.get(entry["serial"], 0) > time.time()
                remote = self.visuals_for(entry["serial"]) if self.visuals_for else None
                layout = self._layout_for(entry["model"])
                bright = int(layout.get("brightness", 60))
                if entry["brightness"] != bright:
                    deck.set_brightness(bright)
                    entry["brightness"] = bright
                size = deck.key_image_format()["size"]
                for idx in range(deck.key_count()):
                    if ident:
                        vis = ("ID" if idx else entry["serial"][-6:], "#FF5E1A", "#FFFFFF", None)
                    elif self.visuals_for:
                        vis = tuple(remote[idx]) if remote and idx < len(remote) else ("", "#000000", "#FFFFFF", None)
                    else:
                        vis = key_visual(self._key(entry, idx), state, counts)
                    if entry["cache"].get(idx) == vis:
                        continue
                    from StreamDeck.ImageHelpers import PILHelper
                    img = render_key(size, *vis)
                    with deck:
                        deck.set_key_image(idx, PILHelper.to_native_key_format(deck, img))
                    entry["cache"][idx] = vis
                    entry["last_io"] = time.time()
            except Exception as exc:
                logger.warning("Stream Deck render failed: %s", exc)
