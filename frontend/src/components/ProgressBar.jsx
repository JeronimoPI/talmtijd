import { useEffect, useRef } from "react";

// Smooth progress bar: between clock updates the fill is extrapolated per animation frame (GPU transform, no re-render).
export const ProgressBar = ({ ms, durationMs, running, color, style, testId = "display-progress-bar" }) => {
  const fill = useRef(null);
  const base = useRef({ ms, running, at: performance.now() });
  if (base.current.ms !== ms || base.current.running !== running) base.current = { ms, running, at: performance.now() };

  useEffect(() => {
    let raf;
    const draw = () => {
      const { ms: m, at } = base.current;
      // extrapolate at most 1.5 s past the last update, so a frozen clock (sync loss) also freezes the bar
      const elapsed = running ? Math.min(performance.now() - at, 1500) : 0;
      const frac = durationMs ? Math.max(0, Math.min(1, (m - elapsed) / durationMs)) : 0;
      if (fill.current) fill.current.style.transform = `scaleX(${frac})`;
      if (running) raf = requestAnimationFrame(draw);
    };
    draw();
    return () => cancelAnimationFrame(raf);
  }, [running, durationMs, ms]);

  return (
    <div data-testid={testId} style={{ background: "rgba(255,255,255,0.12)", overflow: "hidden", ...style }}>
      <div ref={fill} style={{ height: "100%", width: "100%", background: color, transformOrigin: "left center", willChange: "transform" }} />
    </div>
  );
};
