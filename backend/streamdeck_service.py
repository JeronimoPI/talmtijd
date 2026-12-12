import asyncio
import logging
import threading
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


class StreamDeckService:
    def __init__(self, loop, get_state, get_layouts, get_display_counts, run_command):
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
            return {
                "available": self.available,
                "error": self.error,
                "devices": [{"serial": s, "model": e["model"], "deck_type": e["type"],
                             "keys": e["deck"].key_count(), "page": e["page"]} for s, e in self.decks.items()],
            }

    def _layout_for(self, model):
        return self.get_layouts().get(model) or {"pages": [{"keys": []}], "brightness": 60}

    def _run(self):
        try:
            from StreamDeck.DeviceManager import DeviceManager
        except Exception as exc:  # library missing
            self.error = f"library: {exc}"
            return
        last_scan = 0.0
        while not self._stop.is_set():
            if time.time() - last_scan > 2:
                last_scan = time.time()
                try:
                    found = DeviceManager().enumerate()
                    self.available, self.error = True, ""
                    self._sync_devices(found)
                except Exception as exc:
                    self.available, self.error = False, str(exc)
            self._render_all()
            time.sleep(0.2)

    def _sync_devices(self, found):
        serials = set()
        for deck in found:
            try:
                if not deck.is_visual():
                    continue
                if not deck.is_open():
                    deck.open()
                serial = deck.get_serial_number()
                serials.add(serial)
                if serial in self.decks:
                    continue
                deck.reset()
                model = MODEL_BY_KEYS.get(deck.key_count(), "mk2")
                entry = {"deck": deck, "model": model, "type": deck.deck_type(), "page": 0, "cache": {}, "pressed": {}, "brightness": None}
                deck.set_key_callback(lambda d, k, s, e=entry: self._on_key(e, k, s))
                with self._lock:
                    self.decks[serial] = entry
                logger.info("Stream Deck connected: %s %s", entry["type"], serial)
            except Exception as exc:
                logger.warning("Stream Deck open failed: %s", exc)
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
                logger.info("Stream Deck disconnected: %s", serial)

    def _key(self, entry, idx):
        pages = self._layout_for(entry["model"]).get("pages") or [{"keys": []}]
        page = pages[min(entry["page"], len(pages) - 1)]
        keys = page.get("keys", [])
        return keys[idx] if idx < len(keys) else {"action": "none"}

    def _on_key(self, entry, idx, pressed):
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
        state = self.get_state()
        counts = self.get_display_counts()
        for entry in list(self.decks.values()):
            deck = entry["deck"]
            try:
                layout = self._layout_for(entry["model"])
                bright = int(layout.get("brightness", 60))
                if entry["brightness"] != bright:
                    deck.set_brightness(bright)
                    entry["brightness"] = bright
                size = deck.key_image_format()["size"]
                for idx in range(deck.key_count()):
                    vis = key_visual(self._key(entry, idx), state, counts)
                    if entry["cache"].get(idx) == vis:
                        continue
                    from StreamDeck.ImageHelpers import PILHelper
                    img = render_key(size, *vis)
                    with deck:
                        deck.set_key_image(idx, PILHelper.to_native_key_format(deck, img))
                    entry["cache"][idx] = vis
            except Exception as exc:
                logger.warning("Stream Deck render failed: %s", exc)
