import { useCallback, useEffect, useRef, useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { CountdownView } from "../components/CountdownView";
import { useSyncSocket } from "../hooks/useSyncSocket";
import { useI18n } from "../lib/i18n";
import { BACKEND, assetUrl, loadClient, saveClient, wsUrl } from "../lib/api";
import { formatTime, phaseOf, remainingAt } from "../lib/time";
import { fetchMasters } from "../lib/discovery";

const VERSION = "1.0.0";
const LOST_AFTER_MS = 3000;
const startedAt = Date.now();

function ensureClient(params) {
  const c = loadClient();
  if (!c.display_id) c.display_id = `D-${Math.random().toString(36).slice(2, 8).toUpperCase()}`;
  if (params.get("master")) c.master_url = params.get("master");
  if (params.get("name")) c.name = params.get("name");
  if (!c.master_url) c.master_url = BACKEND;
  saveClient(c);
  return c;
}

const Overlay = ({ title, sub, tone = "red", testId, full }) => (
  <div data-testid={testId} className={`absolute inset-0 flex items-center justify-center ${full ? "bg-black" : "bg-black/70"}`}>
    <div className="text-center px-8">
      <div className={`tt-h1 text-5xl sm:text-7xl ${tone === "red" ? "text-[#FF2A2A]" : "text-[#FFD000]"}`}>{title}</div>
      {sub && <div className="mt-4 text-white/70 text-lg tracking-[0.2em] uppercase">{sub}</div>}
    </div>
  </div>
);

const Banner = ({ text }) => (
  <div data-testid="display-sync-warning-banner" className="absolute top-0 inset-x-0 bg-[#DC2626] text-white text-center py-2 font-bold tracking-[0.2em] uppercase text-sm tt-pulse">{text}</div>
);

const IdentifyScreen = ({ name, id }) => (
  <div data-testid="display-identify-overlay" className="absolute inset-0 bg-[#0B1528] flex flex-col items-center justify-center text-white">
    <div className="bg-white rounded-xl p-4"><img src="/logo.png" alt="" className="h-24 w-auto" /></div>
    <div className="tt-h1 text-6xl sm:text-8xl mt-8 text-center px-6">{name}</div>
    <div className="mt-4 text-[#FF5E1A] font-mono text-2xl">{id}</div>
  </div>
);

export default function Display() {
  const { t } = useI18n();
  const nav = useNavigate();
  const [params] = useSearchParams();
  const [client] = useState(() => ensureClient(params));
  const [config, setConfig] = useState(null);
  const [wrongMaster, setWrongMaster] = useState(false);
  const [removed, setRemoved] = useState(false);
  const [identifyUntil, setIdentifyUntil] = useState(0);
  const [, force] = useState(0);
  const stateRef = useRef(null);
  const lostSince = useRef(null);
  const frozen = useRef(null);
  const lastKey = useRef("");
  const clicks = useRef([]);

  const onMessage = useCallback((m) => {
    if (m.type === "state") stateRef.current = m.state;
    if (m.type === "config") {
      const c = loadClient();
      if (c.master_id && c.master_id !== m.master.master_id) return setWrongMaster(true);
      if (!c.master_id) saveClient({ ...c, master_id: m.master.master_id });
      setWrongMaster(false);
      setConfig(m);
    }
    if (m.type === "removed") setRemoved(true);
    if (m.type === "action") {
      if (m.action === "identify") setIdentifyUntil(Date.now() + 8000);
      if (m.action === "refresh" || m.action === "restart") window.location.reload();
    }
  }, []);

  const hello = useCallback(() => ({
    name: client.name, hostname: params.get("hostname") || window.location.hostname, version: VERSION,
    resolution: `${window.screen.width}x${window.screen.height}`, orientation: window.innerWidth >= window.innerHeight ? "landscape" : "portrait",
    user_agent: navigator.userAgent.slice(0, 160), connection_type: navigator.connection?.effectiveType || navigator.connection?.type || "",
  }), [client.name, params]);

  const sock = useSyncSocket({ url: wsUrl(client.master_url, `/api/ws/display?display_id=${client.display_id}`), onMessage, hello, enabled: !removed });

  useEffect(() => {
    const st = setInterval(() => sock.send({
      type: "status", uptime_s: Math.round((Date.now() - startedAt) / 1000), latency_ms: sock.rttRef.current,
      sync_accuracy_ms: sock.accRef.current, resolution: `${window.innerWidth}x${window.innerHeight}`,
      orientation: window.innerWidth >= window.innerHeight ? "landscape" : "portrait",
    }), 3000);
    return () => clearInterval(st);
  }, [sock.send, sock.rttRef, sock.accRef]);

  // 20 Hz tick; re-render only when visible output changes
  useEffect(() => {
    const iv = setInterval(() => {
      const s = stateRef.current;
      const key = `${s ? Math.ceil(remainingAt(s, Date.now() + sock.offsetRef.current) / 1000) : "-"}|${Math.floor(Date.now() / 500) % 2}|${Date.now() - sock.lastMsgRef.current > LOST_AFTER_MS}|${Math.floor(Date.now() / 1000)}`;
      if (key !== lastKey.current) { lastKey.current = key; force((x) => x + 1); }
    }, 50);
    return () => clearInterval(iv);
  }, [sock.offsetRef, sock.lastMsgRef]);

  // Master unreachable: look for the paired Master ID on the network (it may have a new IP)
  const [refinding, setRefinding] = useState(false);
  useEffect(() => {
    if (sock.connected || !client.master_id || removed) { setRefinding(false); return undefined; }
    const iv = setInterval(async () => {
      setRefinding(true);
      const sources = [...new Set([window.location.origin, BACKEND])].filter((s) => s !== client.master_url);
      const found = (await Promise.all(sources.map((s) => fetchMasters(s)))).flat()
        .find((m) => m.master_id === client.master_id && m.url !== client.master_url && !m.duplicate_id);
      if (found) {
        saveClient({ ...loadClient(), master_url: found.url });
        window.location.reload();
      }
    }, 10000);
    return () => clearInterval(iv);
  }, [sock.connected, client.master_id, client.master_url, removed]);

  useEffect(() => {
    const onKey = (e) => {
      if (e.key === "f" || e.key === "F") document.fullscreenElement ? document.exitFullscreen() : document.documentElement.requestFullscreen?.();
      if (e.ctrlKey && e.shiftKey && (e.key === "S" || e.key === "s")) nav("/client-setup");
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [nav]);

  const cornerTap = () => {
    const now = Date.now();
    clicks.current = [...clicks.current.filter((c) => now - c < 1500), now];
    if (clicks.current.length >= 5) nav("/client-setup");
  };

  const s = stateRef.current;
  const now = Date.now();
  const lost = !sock.connected || now - sock.lastMsgRef.current > LOST_AFTER_MS;
  if (lost && s && lostSince.current === null) { lostSince.current = now; frozen.current = remainingAt(s, now + sock.offsetRef.current); }
  if (!lost) lostSince.current = null;
  const lostFor = lostSince.current ? now - lostSince.current : 0;

  let ms = s ? remainingAt(s, now + sock.offsetRef.current) : 0;
  let overlay = null;
  const mode = config?.master.sync_loss_mode || "hold";
  const grace = (config?.master.sync_loss_grace_s ?? 5) * 1000;
  let black = false;

  if (lost && s) {
    if (mode === "freeze") { ms = frozen.current; overlay = <Banner text={t("syncLost")} />; }
    if (mode === "continue") overlay = <Banner text={t("syncLost")} />;
    if (mode === "warning") overlay = <Overlay testId="display-sync-lost-banner" title={t("syncLost")} sub={formatTime(ms, "mss")} tone="yellow" />;
    if (mode === "black") black = true;
    if (mode === "hold") {
      if (lostFor > grace) { ms = remainingAt(s, lostSince.current + grace + sock.offsetRef.current); overlay = <Overlay testId="display-sync-lost-banner" title={t("syncLost")} sub={t("syncLostSub")} />; }
    }
  }

  const d = config?.display || {};
  const base = client.master_url;
  const p = config?.profile;

  return (
    <div className="fixed inset-0 bg-black tt-nocursor select-none" data-testid="display-page" data-sync-accuracy={sock.accRef.current ?? ""} data-phase={p ? phaseOf(ms, p) : ""}>
      {config && !wrongMaster && (
        <CountdownView
          profile={p}
          ms={ms}
          status={s?.status}
          durationMs={s?.duration_ms}
          blackout={black || s?.blackout || d.blackout || d.enabled === false}
          eventName={config.master.event_name}
          logoSrc={assetUrl(base, p?.logo_url) || "/logo.png"}
          clubLogoSrc={assetUrl(base, p?.club_logo_url)}
          overlay={overlay}
        />
      )}
      {!config && !wrongMaster && <Overlay testId="display-connecting" title={t("connecting")} sub={client.master_url} tone="yellow" full />}
      {removed && <Overlay testId="display-removed" title={t("removedScreen")} sub={t("removedSub")} tone="yellow" full />}
      {wrongMaster && <Overlay testId="display-wrong-master" title={t("wrongMaster")} sub={t("wrongMasterSub")} full />}
      {identifyUntil > now && <IdentifyScreen name={d.name || client.name || client.display_id} id={client.display_id} />}
      {refinding && <div data-testid="display-refinding-indicator" className="absolute bottom-2 right-3 text-xs text-white/50 tracking-[0.2em] uppercase">{t("refinding")}</div>}
      <div className="absolute top-0 left-0 w-16 h-16" onClick={cornerTap} data-testid="display-setup-corner" />
    </div>
  );
}
