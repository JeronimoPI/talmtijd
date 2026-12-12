import { useEffect, useRef, useState } from "react";
import { FONT_STACKS, formatTime, phaseOf } from "../lib/time";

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

// Pure presentational countdown. Fits any resolution via container measurement.
export const CountdownView = ({ profile: p, ms, status, blackout, eventName, logoSrc, clubLogoSrc, durationMs, overlay, testId = "display-countdown-clock" }) => {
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
  const widthFactor = (chars - (text.includes(":") ? 0.6 : 0)) * 0.62 + (flag ? 0.75 : 0);
  const fontPx = Math.max(8, Math.min(availH * 0.92, availW / widthFactor) * (p.font_size_pct / 100));
  const justify = p.align === "left" ? "flex-start" : p.align === "right" ? "flex-end" : "center";
  const progress = durationMs ? Math.max(0, Math.min(1, ms / durationMs)) : 0;

  return (
    <div ref={outer} className="relative w-full h-full overflow-hidden" style={{ background: blackout ? "#000" : p.bg_color }} data-testid={testId}>
      {!blackout && W > 0 && (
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
                {p.show_title && p.title_text && <div style={{ fontSize: headerH * 0.36, fontWeight: 700 }} data-testid="display-title">{p.title_text}</div>}
                {p.show_event && eventName && <div style={{ fontSize: headerH * 0.28, opacity: 0.75, fontWeight: 600 }} data-testid="display-event-name">{eventName}</div>}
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
                opacity: blink && !blinkOn ? 0 : 1, whiteSpace: "nowrap",
              }}
            >
              {text}
            </span>
          </div>
          {p.show_progress && (
            <div style={{ height: footerH * 0.5, marginTop: footerH * 0.5, background: "rgba(255,255,255,0.12)" }}>
              <div style={{ height: "100%", width: `${progress * 100}%`, background: color, transition: status === "running" ? "width 0.2s linear" : "none" }} />
            </div>
          )}
        </div>
      )}
      {overlay}
    </div>
  );
};
