export const pad = (n) => String(n).padStart(2, "0");

export function formatTime(ms, fmt = "mss") {
  const s = Math.max(0, Math.ceil(ms / 1000));
  const m = Math.floor(s / 60);
  const ss = s % 60;
  if (fmt === "mmss") return `${pad(m)}:${pad(ss)}`;
  if (fmt === "ss") return String(s);
  if (fmt === "auto") return s < 60 ? String(s) : `${m}:${pad(ss)}`;
  return `${m}:${pad(ss)}`;
}

export const secLabel = (s) => (s >= 60 ? `${Math.floor(s / 60)}:${pad(s % 60)}` : `${s}s`);

export function remainingAt(state, serverNow) {
  if (!state) return 0;
  if (state.status === "running") return Math.max(0, state.remaining_ms - (serverNow - state.server_ts));
  return state.remaining_ms;
}

export function phaseOf(ms, profile) {
  const s = Math.ceil(ms / 1000);
  if (s <= 0) return "end";
  if (s <= (profile?.warn_threshold_s ?? 15)) return "warn";
  return "normal";
}

export function parseTime(str) {
  const v = String(str || "").trim();
  if (!v) return null;
  if (v.includes(":")) {
    const [m, s] = v.split(":").map((x) => parseInt(x, 10) || 0);
    return m * 60 + s;
  }
  const n = parseInt(v, 10);
  return Number.isFinite(n) ? n : null;
}

export const EVENTS = [
  { nl: "Verspringen", en: "Long jump" },
  { nl: "Hink-stap-springen", en: "Triple jump" },
  { nl: "Hoogspringen", en: "High jump" },
  { nl: "Polsstokhoogspringen", en: "Pole vault" },
  { nl: "Kogelstoten", en: "Shot put" },
  { nl: "Discuswerpen", en: "Discus throw" },
  { nl: "Kogelslingeren", en: "Hammer throw" },
  { nl: "Speerwerpen", en: "Javelin throw" },
];

export const FONT_STACKS = {
  Chivo: "'Chivo', 'Arial Black', sans-serif",
  "IBM Plex Sans": "'IBM Plex Sans', Arial, sans-serif",
  Arial: "Arial, Helvetica, sans-serif",
  Mono: "'DejaVu Sans Mono', Menlo, Consolas, monospace",
};

export const RESOLUTIONS = [
  [1920, 1080], [1280, 720], [1920, 360], [2560, 720], [720, 540], [1080, 1920],
];
