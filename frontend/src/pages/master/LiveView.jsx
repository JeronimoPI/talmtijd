import { toast } from "sonner";
import { useEffect, useRef } from "react";
import { CountdownView } from "../../components/CountdownView";
import { useNow } from "../../hooks/useSyncSocket";
import { remainingAt } from "../../lib/time";
import { BACKEND, assetUrl } from "../../lib/api";
import { useMaster } from "./MasterContext";
import { LiveCorner } from "./LiveCorner";
import { enterFullscreen } from "../../lib/screens";

export const isLocalScreen = () => ["localhost", "127.0.0.1", "::1"].includes(window.location.hostname);

// Hidden touch exit: three taps in the top-left corner within 1.5 s (can be disabled in Settings)
const useCornerTaps = (enabled, onExit) => {
  const taps = useRef([]);
  return (e) => {
    if (!enabled) return;
    const p = e.touches?.[0] || e;
    if (p.clientX > window.innerWidth * 0.15 || p.clientY > window.innerHeight * 0.15) return;
    const now = Date.now();
    taps.current = [...taps.current.filter((t) => now - t < 1500), now];
    if (taps.current.length >= 3) { taps.current = []; onExit(); }
  };
};

// LIVE: the local admin window becomes a fullscreen countdown. Only presentation changes; socket/services keep running.
export const LiveView = ({ onExit }) => {
  const { state, settings, profiles, sock } = useMaster();
  const now = useNow(100);
  const corner = settings?.live_corner && settings.live_corner !== "off";
  const screenWant = settings?.live_screen || "";
  const exitKey = (settings?.live_exit_key || "").toLowerCase();
  const tap = useCornerTaps(settings?.live_touch_exit !== false, onExit);

  useEffect(() => {
    toast.dismiss();
    enterFullscreen(screenWant);
    const key = (e) => { if (e.key === "Escape" || (exitKey && e.key.toLowerCase() === exitKey)) onExit(); };
    const fs = () => { if (!document.fullscreenElement && fs.was) onExit(); fs.was = !!document.fullscreenElement; };
    window.addEventListener("keydown", key);
    document.addEventListener("fullscreenchange", fs);
    document.body.style.overflow = "hidden";
    return () => {
      window.removeEventListener("keydown", key);
      document.removeEventListener("fullscreenchange", fs);
      document.body.style.overflow = "";
      if (document.fullscreenElement) document.exitFullscreen().catch(() => {});
    };
  }, [exitKey, onExit, screenWant]);

  const pid = settings?.local_profile_id || "local";
  const profile = profiles.find((p) => p.id === pid) || profiles.find((p) => p.id === "local") || profiles[0];
  const ms = state ? remainingAt(state, now + sock.offsetRef.current) : 0;
  return (
    <div data-testid="live-view" onMouseDown={tap} onTouchStart={tap}
      className={`fixed inset-0 z-[100] bg-black select-none ${settings?.live_hide_cursor !== false ? "tt-nocursor" : ""}`}>
      {profile && state && (
        <CountdownView profile={profile} ms={ms} status={state.status} durationMs={state.duration_ms} blackout={state.blackout}
          eventName={corner ? undefined : settings?.event_name} logoSrc={assetUrl(BACKEND, profile.logo_url) || "/logo.png"} clubLogoSrc={assetUrl(BACKEND, profile.club_logo_url)} testId="live-countdown-clock" />
      )}
      {profile && <LiveCorner corner={settings?.live_corner} eventName={settings?.event_name}
        logo={assetUrl(BACKEND, profile.club_logo_url) || assetUrl(BACKEND, profile.logo_url) || "/logo.png"} />}
    </div>
  );
};
