import { useCallback, useEffect, useRef } from "react";

const AGENT = "http://127.0.0.1:8090";

// Local device agent (Pi): heartbeat for the watchdog, device info, kiosk restart / reboot.
export function useAgent(key) {
  const info = useRef(null);
  useEffect(() => {
    if (!key) return undefined;
    const beat = async () => {
      try {
        const r = await fetch(`${AGENT}/heartbeat`, { method: "POST", headers: { "X-Agent-Key": key } });
        info.current = r.ok ? await r.json() : null;
      } catch {
        info.current = null;
      }
    };
    beat();
    const iv = setInterval(beat, 2000);
    return () => clearInterval(iv);
  }, [key]);

  const call = useCallback(async (action) => {
    if (!key) throw new Error("no_agent");
    const r = await fetch(`${AGENT}/${action === "reboot" ? "reboot" : "restart-kiosk"}`, { method: "POST", headers: { "X-Agent-Key": key } });
    if (!r.ok) throw new Error(`agent_${r.status}`);
  }, [key]);

  return { info, call };
}

// Reload the page after an uncaught error so a broken display recovers by itself.
export function useCrashReload(delay = 5000) {
  useEffect(() => {
    let timer;
    const onErr = () => {
      if (!timer) timer = setTimeout(() => window.location.reload(), delay);
    };
    window.addEventListener("error", onErr);
    return () => window.removeEventListener("error", onErr);
  }, [delay]);
}
