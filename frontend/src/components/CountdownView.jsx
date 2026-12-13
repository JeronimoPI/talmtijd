import { useEffect, useRef, useState } from "react";
import { FONT_STACKS, formatTime, phaseOf } from "../lib/time";
import { layoutOf } from "../lib/layout";
import { ProgressBar } from "./ProgressBar";

function useSize(ref) {
  const [size, setSize] = useState({ w: 0, h: 0 });
  useEffect(() => {
    if (!ref.current) return undefined;
    const ro = new ResizeObserver(([e]) => setSize({ w: e.contentRect.width, h: e.contentRect.height }));
    ro.observe(ref.current);
    return () => ro.disconnect();
  }, [ref]);
  return size;
}

const YellowFlag = ({ size }) => (
  <svg width={size} height={size} viewBox="0 0 24 24" data-testid="display-yellow-flag" style={{ flexShrink: 0 }}>
    <rect x="3" y="2" width="2" height="21" fill="#BFBFBF" />
    <rect x="5" y="3" width="16" height="11" fill="#FFD000" />
  </svg>
);

const LogoBox = ({ src, h }) =>
  src ? (
    <div style={{ background: "#fff", padding: h * 0.08, borderRadius: 4, height: h, display: "flex", alignItems: "center" }}>
      <img src={src} alt="" style={{ height: "100%", width: "auto", objectFit: "contain" }} />
    </div>
  ) : null;

const at = (el, extra = {}) => ({ position: "absolute", left: `${el.x}%`, top: `${el.y}%`, transform: "translate(-50%, -50%)", ...extra });
const SHADOW = "0 0.03em 0.08em rgba(0,0,0,0.9), 0 0 0.25em rgba(0,0,0,0.55)";
const TEXT = { fontFamily: FONT_STACKS["IBM Plex Sans"], textTransform: "uppercase", letterSpacing: "0.18em", lineHeight: 1.1, whiteSpace: "nowrap" };

const rgba = (hex, a) => {
  const h = (hex || "#000000").replace("#", "");
  const n = parseInt(h.length === 3 ? h.split("").map((c) => c + c).join("") : h.slice(0, 6), 16) || 0;
  return `rgba(${(n >> 16) & 255}, ${(n >> 8) & 255}, ${n & 255}, ${a})`;
};
// Coloured box behind the time (and optionally the texts) for busy video backgrounds
export const boxStyle = (p, text = false) => (!p.box_enabled || (text && !p.box_text_too) ? {} : {
  background: rgba(p.box_color, (p.box_opacity ?? 80) / 100), borderRadius: `${(p.box_radius ?? 12) / 100}em`,
  padding: text ? "0.25em 0.6em" : "0.06em 0.22em", ...(p.box_border ? { boxShadow: `inset 0 -0.07em 0 ${p.box_border}` } : {}),
});

// Drag support for the profile preview: keeps the grab offset, snaps to the centre lines, works rotated (portrait)
const makeDrag = (box, rotate, edit, L, setGuide) => (e, k) => {
  e.preventDefault();
  e.stopPropagation();
  e.currentTarget.closest("[tabindex]")?.focus({ preventScroll: true });  // arrow keys nudge right after selecting
  edit.onSelect(k);
  const sx = e.clientX, sy = e.clientY, ox = L[k].x, oy = L[k].y;
  const move = (ev) => {
    const r = box.current.getBoundingClientRect();
    const dx = rotate ? ((ev.clientY - sy) / r.height) * 100 : ((ev.clientX - sx) / r.width) * 100;
    const dy = rotate ? (-(ev.clientX - sx) / r.width) * 100 : ((ev.clientY - sy) / r.height) * 100;
    const snap = (v) => (Math.abs(v - 50) < 1.5 ? 50 : Math.round(Math.max(0, Math.min(100, v)) * 2) / 2);
    const x = snap(ox + dx), y = snap(oy + dy);
    setGuide({ x: x === 50, y: y === 50 });
    edit.onMove(k, x, y);
  };
  const up = () => { window.removeEventListener("pointermove", move); window.removeEventListener("pointerup", up); setGuide(null); };
  window.addEventListener("pointermove", move);
  window.addEventListener("pointerup", up);
};

const Guides = ({ g }) => (g ? <>
  {g.x && <div data-testid="layout-guide-x" style={{ position: "absolute", left: "50%", top: 0, bottom: 0, borderLeft: "1px dashed #FF5E1A" }} />}
  {g.y && <div data-testid="layout-guide-y" style={{ position: "absolute", top: "50%", left: 0, right: 0, borderTop: "1px dashed #FF5E1A" }} />}
</> : null);

// Free layout: every element has its own position (% of screen, centre) and size (% of screen height)
const CustomLayout = ({ p, W, H, rotate, text, color, flag, hide, eventName, logoSrc, clubLogoSrc, ms, durationMs, status, phase, edit }) => {
  const L = layoutOf(p);
  const box = useRef(null);
  const [guide, setGuide] = useState(null);
  const startDrag = makeDrag(box, rotate, edit, L, setGuide);
  const dd = (k, style) => (!edit ? { style } : {
    style: { ...style, cursor: "move", touchAction: "none", outline: edit.selected === k ? "2px dashed #FF5E1A" : "1px dashed rgba(255,255,255,0.25)", outlineOffset: 3 },
    onPointerDown: (e) => startDrag(e, k), "data-drag": k,
  });
  const widthFactor = (Math.max(text.length, 1) - (text.includes(":") ? 0.6 : 0)) * 0.62 + (flag ? 0.75 : 0) + (p.box_enabled ? 0.5 : 0);
  const fontPx = Math.max(8, Math.min((H * L.time.size) / 100, (W * 0.98) / widthFactor));
  return (
    <div ref={box} data-testid="display-custom-layout" style={{ position: "absolute", width: W, height: H, left: "50%", top: "50%", transform: `translate(-50%, -50%) ${rotate ? "rotate(90deg)" : ""}`, color: p.text_color }}>
      {p.show_logo && logoSrc && <div {...dd("logo", at(L.logo))} data-testid="display-logo"><LogoBox src={logoSrc} h={(H * L.logo.size) / 100} /></div>}
      {p.show_logo && clubLogoSrc && <div {...dd("club_logo", at(L.club_logo))} data-testid="display-club-logo"><LogoBox src={clubLogoSrc} h={(H * L.club_logo.size) / 100} /></div>}
      {p.show_title && p.title_text && <div {...dd("title", at(L.title, { ...TEXT, fontSize: (H * L.title.size) / 100, fontWeight: 700, ...boxStyle(p, true) }))} data-testid="display-title">{p.title_text}</div>}
      {p.show_event && eventName && <div {...dd("event", at(L.event, { ...TEXT, fontSize: (H * L.event.size) / 100, fontWeight: 600, ...(p.box_enabled && p.box_text_too ? boxStyle(p, true) : { opacity: 0.75 }) }))} data-testid="display-event-name">{eventName}</div>}
      <div {...dd("time", at(L.time, { display: "flex", alignItems: "center", gap: fontPx * 0.08 }))}>
        {flag && <YellowFlag size={fontPx * 0.6} />}
        <span data-testid="display-time-text" data-phase={phase} style={{ fontFamily: FONT_STACKS[p.font_family] || FONT_STACKS.Chivo, fontWeight: p.font_weight, fontSize: fontPx, color, lineHeight: 1, fontVariantNumeric: "tabular-nums", letterSpacing: "-0.02em", opacity: hide ? 0 : 1, whiteSpace: "nowrap", ...boxStyle(p) }}>{text}</span>
      </div>
      {p.show_progress && (
        <div {...dd("progress", at(L.progress, { width: `${L.progress.width}%`, height: Math.max(2, (H * L.progress.size) / 100) }))}>
          <ProgressBar ms={ms} durationMs={durationMs} running={status === "running"} color={color} style={{ width: "100%", height: "100%", ...(p.box_enabled ? { background: rgba(p.box_color, (p.box_opacity ?? 80) / 100) } : {}) }} />
        </div>
      )}
      <Guides g={guide} />
    </div>
  );
};

// Pure presentational countdown. Fits any resolution via container measurement.
export const CountdownView = ({ profile: p, ms, status, blackout, eventName, logoSrc, clubLogoSrc, durationMs, overlay, edit, testId = "display-countdown-clock" }) => {
  const outer = useRef(null);
  const { w: ow, h: oh } = useSize(outer);
  if (!p) return <div ref={outer} className="w-full h-full bg-black" />;
  const rotate = p.orientation === "portrait" && ow > oh;
  const W = rotate ? oh : ow;
  const H = rotate ? ow : oh;
  const phase = phaseOf(ms, p);
  const blinkOn = Math.floor(Date.now() / 500) % 2 === 0;
  const blink = (phase === "warn" && p.blink_warning) || (phase === "end" && p.blink_end);
  const color = phase === "end" ? p.end_color : phase === "warn" ? p.warn_color : p.text_color;
  let text = formatTime(ms, p.format);
  if (phase === "end" && p.end_behavior === "text") text = p.end_text || "";
  if (phase === "end" && p.end_behavior === "blank") text = "";
  const hasHeader = p.show_title || p.show_event || p.show_logo;
  const margin = Math.min(W, H) * (p.margin_pct / 100);
  const headerH = hasHeader ? H * 0.16 : 0;
  const footerH = p.show_progress ? H * 0.05 : 0;
  const availW = W - margin * 2;
  const availH = H - margin * 2 - headerH - footerH;
  const chars = Math.max(text.length, 1);
  const flag = p.yellow_flag && phase === "warn";
  const widthFactor = (chars - (text.includes(":") ? 0.6 : 0)) * 0.62 + (flag ? 0.75 : 0) + (p.box_enabled ? 0.5 : 0);
  const fontPx = Math.max(8, Math.min(availH * 0.92, availW / widthFactor) * (p.font_size_pct / 100));
  const justify = p.align === "left" ? "flex-start" : p.align === "right" ? "flex-end" : "center";

  return (
    <div ref={outer} className="relative w-full h-full overflow-hidden" data-transparent={p.transparent_bg ? "true" : undefined} data-testid={testId}
      style={{ background: p.transparent_bg ? "transparent" : blackout ? "#000" : p.bg_color, textShadow: p.text_shadow ? SHADOW : undefined }}>
      {!blackout && W > 0 && p.layout_mode === "custom" && (
        <CustomLayout p={p} W={W} H={H} rotate={rotate} text={text} color={color} flag={flag} hide={blink && !blinkOn}
          eventName={eventName} logoSrc={logoSrc} clubLogoSrc={clubLogoSrc} ms={ms} durationMs={durationMs} status={status} phase={phase} edit={edit} />
      )}
      {!blackout && W > 0 && p.layout_mode !== "custom" && (
        <div
          style={{
            position: "absolute", width: W, height: H, left: "50%", top: "50%",
            transform: `translate(-50%, -50%) ${rotate ? "rotate(90deg)" : ""}`,
            padding: margin, display: "flex", flexDirection: "column",
          }}
        >
          {hasHeader && (
            <div style={{ height: headerH, display: "flex", alignItems: "center", gap: headerH * 0.3, color: p.text_color }}>
              {p.show_logo && <LogoBox src={logoSrc} h={headerH * 0.8} />}
              <div style={{ flex: 1, minWidth: 0, fontFamily: FONT_STACKS["IBM Plex Sans"], textTransform: "uppercase", letterSpacing: "0.18em", lineHeight: 1.1 }}>
                {p.show_title && p.title_text && <div style={{ fontSize: headerH * 0.36, fontWeight: 700, ...(p.box_enabled && p.box_text_too ? { ...boxStyle(p, true), display: "inline-block" } : {}) }} data-testid="display-title">{p.title_text}</div>}
                {p.show_event && eventName && <div style={{ fontSize: headerH * 0.28, fontWeight: 600, ...(p.box_enabled && p.box_text_too ? { ...boxStyle(p, true), display: "inline-block" } : { opacity: 0.75 }) }} data-testid="display-event-name">{eventName}</div>}
              </div>
              {p.show_logo && clubLogoSrc && <LogoBox src={clubLogoSrc} h={headerH * 0.8} />}
            </div>
          )}
          <div style={{ flex: 1, display: "flex", alignItems: "center", justifyContent: justify, gap: fontPx * 0.08, minHeight: 0 }}>
            {flag && <YellowFlag size={fontPx * 0.6} />}
            <span
              data-testid="display-time-text"
              data-phase={phase}
              style={{
                fontFamily: FONT_STACKS[p.font_family] || FONT_STACKS.Chivo, fontWeight: p.font_weight, fontSize: fontPx,
                color, lineHeight: 1, fontVariantNumeric: "tabular-nums", letterSpacing: "-0.02em",
                opacity: blink && !blinkOn ? 0 : 1, whiteSpace: "nowrap", ...boxStyle(p),
              }}
            >
              {text}
            </span>
          </div>
          {p.show_progress && <ProgressBar ms={ms} durationMs={durationMs} running={status === "running"} color={color} style={{ height: footerH * 0.5, marginTop: footerH * 0.5 }} />}
        </div>
      )}
      {overlay}
    </div>
  );
};
