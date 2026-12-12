import { useCallback, useEffect, useRef, useState } from "react";
import axios from "axios";
import { CountdownView } from "../components/CountdownView";
import { SpeedLines } from "../components/Brand";
import { useSyncSocket } from "../hooks/useSyncSocket";
import { useAgent, useCrashReload } from "../hooks/useAgent";
import { useI18n } from "../lib/i18n";
import { BACKEND, assetUrl, wsUrl } from "../lib/api";
import { formatTime, remainingAt } from "../lib/time";

const VERSION = "1.2.0";
const KEY = "tt_screen";
const LOST_AFTER_MS = 3000;
const startedAt = Date.now();
const sessionId = Math.random().toString(36).slice(2, 12);
const newUuid = () => (window.crypto?.randomUUID ? window.crypto.randomUUID() : `${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 14)}`);
const load = () => { try { return JSON.parse(localStorage.getItem(KEY)) || {}; } catch { return {}; } };
const store = (v) => localStorage.setItem(KEY, JSON.stringify(v));

const deviceType = () => (/iPad|Tablet|Android(?!.*Mobile)/i.test(navigator.userAgent) ? "tablet" : /Mobi|iPhone|Android/i.test(navigator.userAgent) ? "phone" : /SMART-TV|SmartTV|Tizen|Web0S/i.test(navigator.userAgent) ? "tv" : /Raspberry|aarch64|armv7/i.test(navigator.userAgent) ? "raspberry-pi" : "desktop");

async function announce(base, name) {
  for (let i = 0; i < 3; i += 1) {
    const uuid = newUuid();
    try {
      const { data } = await axios.post(`${base}/api/screens/announce`, {
        uuid, name, session_id: sessionId, device_type: deviceType(), browser: navigator.userAgent.slice(0, 160),
        resolution: `${window.screen.width}x${window.screen.height}`, viewport: `${window.innerWidth}x${window.innerHeight}`, version: VERSION,
      });
      return { uuid, name, token: data.token, short_code: data.short_code };
    } catch (e) {
      if (e.response?.status !== 409) throw e;
    }
  }
  throw new Error("announce_failed");
}

const NameForm = ({ initial, onDone, error }) => {
  const { t } = useI18n();
  const [name, setName] = useState(initial || "");
  return (
    <form className="relative z-10 w-full max-w-lg px-6" onSubmit={(e) => { e.preventDefault(); if (name.trim()) onDone(name.trim()); }} data-testid="screen-name-form">
      <div className="tt-eyebrow !text-white/60">Talmtijd · {t("screenReg")}</div>
      <h1 className="tt-h1 text-4xl sm:text-5xl mt-2 text-white">{t("screenNameTitle")}</h1>
      <p className="text-white/60 mt-3 text-sm">{t("screenNameHint")}</p>
      <input data-testid="screen-name-input" autoFocus value={name} maxLength={60} onChange={(e) => setName(e.target.value)} placeholder="Tablet PCO001"
        className="mt-6 w-full h-16 rounded-xl bg-white/10 border-2 border-white/10 focus:border-[#FF5E1A] outline-none px-5 text-2xl font-bold text-white" />
      {error && <div className="mt-3 text-red-400 font-semibold" data-testid="screen-announce-error">{error}</div>}
      <button data-testid="screen-announce-button" type="submit" className="tt-btn tt-btn-orange w-full mt-5 text-lg" disabled={!name.trim()}>{t("announce")}</button>
    </form>
  );
};

const Standby = ({ me, status, connected, t }) => (
  <div className="relative z-10 text-center px-8" data-testid="screen-standby">
    <div className="tt-eyebrow !text-white/50">Talmtijd</div>
    <div className="tt-h1 text-5xl sm:text-7xl text-white mt-3" data-testid="screen-standby-name">{me.name}</div>
    <div className="mt-6 inline-block rounded-2xl border-2 border-white/15 px-8 py-4">
      <div className="tt-eyebrow !text-white/50">{t("screenCode")}</div>
      <div className="font-mono text-5xl sm:text-6xl font-bold tracking-[0.3em] text-[#FF5E1A] mt-1" data-testid="screen-short-code">{me.short_code}</div>
    </div>
    <div className={`mt-8 text-lg font-bold uppercase tracking-[0.2em] ${status === "rejected" || status === "blocked" ? "text-red-400" : "text-white/80"}`} data-testid="screen-standby-status">
      {t(`sb_${status}`)}
    </div>
    <div className={`mt-3 text-xs uppercase tracking-[0.25em] ${connected ? "text-green-400" : "text-red-400 tt-pulse"}`} data-testid="screen-connection-status">
      ● {connected ? t("connected") : t("disconnected")}
    </div>
  </div>
);

const IdentifyScreen = ({ me, color }) => (
  <div data-testid="display-identify-overlay" className="absolute inset-0 z-30 flex flex-col items-center justify-center text-white" style={{ background: color || "#FF5E1A" }}>
    <div className="tt-h1 text-6xl sm:text-9xl text-center px-6 drop-shadow-lg">{me.name}</div>
    <div className="mt-6 font-mono font-bold text-5xl sm:text-7xl tracking-[0.3em] bg-black/30 rounded-2xl px-8 py-3">{me.short_code}</div>
  </div>
);

const Lost = ({ title, sub, tone = "red" }) => (
  <div data-testid="display-sync-lost-banner" className="absolute inset-0 flex items-center justify-center bg-black/75">
    <div className="text-center px-8">
      <div className={`tt-h1 text-5xl sm:text-7xl ${tone === "red" ? "text-[#FF2A2A]" : "text-[#FFD000]"}`}>{title}</div>
      {sub && <div className="mt-4 text-white/70 text-lg tracking-[0.2em] uppercase">{sub}</div>}
    </div>
  </div>
);

export default function Screen() {
  const { t } = useI18n();
  const params = new URLSearchParams(window.location.search);
  const base = (params.get("registry") || BACKEND).replace(/\/$/, "");
  const [me, setMe] = useState(() => {
    const s = load();
    if (params.get("agent_key")) s.agent_key = params.get("agent_key");
    if (!s.name && params.get("name")) s.name = params.get("name");
    store(s);
    return s;
  });
  const [screen, setScreen] = useState(() => (me.token && load().cache?.screen) || null);
  const [config, setConfig] = useState(() => (me.token && load().cache?.config) || null);
  const [fallback, setFallback] = useState(false);
  const [identify, setIdentify] = useState(null);
  const [removed, setRemoved] = useState(false);
  const [err, setErr] = useState("");
  const [, force] = useState(0);
  const stateRef = useRef(null);
  const dirStateRef = useRef(null);
  const revRef = useRef(screen ? screen.rev : -1);
  const masterRef = useRef(screen?.master?.id || null);
  const badSince = useRef(null);
  const linkRef = useRef({ s: null, off: 0 });
  const lostSince = useRef(null);
  const frozen = useRef(null);
  const lastKey = useRef("");
  const lastRender = useRef(Date.now());
  const sendRef = useRef(() => {});
  const agent = useAgent(me.agent_key);
  useCrashReload();

  const announcing = useRef(false);
  const doAnnounce = useCallback(async (name) => {
    if (announcing.current) return;  // one request at a time (remounts / double effects)
    announcing.current = true;
    setErr("");
    try {
      const reg = await announce(base, name);
      const next = { ...load(), ...reg };
      store(next);
      setRemoved(false);
      setMe(next);
    } catch (e) {
      setErr(e.response?.status === 429 ? t("tooMany") : t("connFail"));
    } finally {
      announcing.current = false;
    }
  }, [base, t]);

  // Unattended native clients (kiosk URL with ?name=) announce themselves automatically
  useEffect(() => { if (!me.token && me.name && params.get("name") && !removed) doAnnounce(me.name); }, []); // eslint-disable-line react-hooks/exhaustive-deps

  const onMessage = useCallback((m) => {
    if (m.type === "unauthorized") {  // credential no longer valid -> secure re-pairing as a new pending device
      const s = { ...load(), token: null, uuid: null, cache: null };
      store(s);
      setMe(s);
      if (s.name) doAnnounce(s.name);
      return;
    }
    if (m.type === "removed") {
      store({ ...load(), token: null, uuid: null, cache: null });
      setRemoved(true);
      setMe((x) => ({ ...x, token: null }));
      return;
    }
    if (m.type === "screen") {
      revRef.current = m.rev;
      masterRef.current = m.master?.id || null;
      if (!m.master) { stateRef.current = null; setConfig(null); }
      setScreen(m);
      store({ ...load(), cache: { ...load().cache, screen: m, ...(m.master ? {} : { config: null }) } });
      setMe((x) => (x.name === m.name ? x : (store({ ...load(), name: m.name }), { ...x, name: m.name })));
    }
    if (m.type === "config" && m.rev === revRef.current) { setConfig(m); store({ ...load(), cache: { ...load().cache, config: m } }); }
    if (m.type === "state" && m.rev === revRef.current && m.master_id === masterRef.current) stateRef.current = m.state;
    if (m.type === "action") {
      if (m.action === "identify") setIdentify({ color: m.color, until: Date.now() + 60000 });
      if (m.action === "identify_off") setIdentify(null);
      if (m.action === "refresh") window.location.reload();
      if (m.action === "restart_kiosk" || m.action === "reboot") {
        agent.call(m.action).then(() => sendRef.current({ type: "action_result", action: m.action, ok: true }))
          .catch((e) => sendRef.current({ type: "action_result", action: m.action, ok: false, error: String(e.message || e) }));
      }
    }
  }, [agent, doAnnounce]);

  const sock = useSyncSocket({ url: me.token ? wsUrl(base, `/api/ws/screen?id=${me.uuid}&token=${me.token}`) : null, onMessage, enabled: !!me.token && !removed });
  sendRef.current = sock.send;

  // Fallback: registry unreachable (or not relaying) -> stream the time directly from the assigned Master
  const direct = screen?.status === "approved" && screen?.master ? screen.direct : null;
  const onDirect = useCallback((m) => {
    if (m.type === "state" && m.rev === revRef.current) dirStateRef.current = m.state;
    if (m.type === "revoked" || m.type === "unauthorized") dirStateRef.current = null;
  }, []);
  const dsock = useSyncSocket({ url: direct && me.uuid ? wsUrl(direct.url, `/api/ws/direct?id=${me.uuid}&rev=${screen.rev}&key=${direct.key}`) : null, onMessage: onDirect, enabled: fallback && !!direct });
  useEffect(() => {
    const iv = setInterval(() => {
      const healthy = sock.connected && Date.now() - sock.lastMsgRef.current < LOST_AFTER_MS && stateRef.current;
      if (healthy) { badSince.current = null; dirStateRef.current = null; setFallback(false); return; }
      if (badSince.current === null) badSince.current = Date.now();
      if (Date.now() - badSince.current > 3000) setFallback(true);
    }, 500);
    return () => clearInterval(iv);
  }, [sock.connected, sock.lastMsgRef]);
  useEffect(() => { dirStateRef.current = null; }, [direct?.key]);

  const { send: sockSend, rttRef, accRef } = sock;
  useEffect(() => {
    const iv = setInterval(() => {
      const a = agent.info.current;
      sockSend({
        type: "status", session_id: sessionId, uptime_s: Math.round((Date.now() - startedAt) / 1000), latency_ms: rttRef.current,
        sync_accuracy_ms: accRef.current, resolution: `${window.screen.width}x${window.screen.height}`, viewport: `${window.innerWidth}x${window.innerHeight}`,
        orientation: window.innerWidth >= window.innerHeight ? "landscape" : "portrait", version: VERSION,
        render_lag_ms: Date.now() - lastRender.current, agent: !!a,
        ...(a ? { agent_version: a.agent_version, temperature: a.temperature, system_uptime_s: a.system_uptime_s, hostname: a.hostname } : {}),
      });
    }, 3000);
    return () => clearInterval(iv);
  }, [sockSend, rttRef, accRef, agent.info]);

  useEffect(() => {
    const iv = setInterval(() => {
      lastRender.current = Date.now();
      const { s, off } = linkRef.current;
      const key = `${s ? Math.ceil(remainingAt(s, Date.now() + off) / 1000) : "-"}|${Math.floor(Date.now() / 500) % 2}|${Math.floor(Date.now() / 1000)}`;
      if (key !== lastKey.current) { lastKey.current = key; force((x) => x + 1); }
    }, 50);
    return () => clearInterval(iv);
  }, []);

  useEffect(() => {
    const onKey = (e) => { if (e.key === "f" || e.key === "F") document.fullscreenElement ? document.exitFullscreen() : document.documentElement.requestFullscreen?.(); };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  const now = Date.now();
  if (identify && identify.until < now) setTimeout(() => setIdentify(null), 0);
  const active = screen?.status === "approved" && screen?.master && config;
  const transparent = !!(active && config.profile?.transparent_bg);
  // Livestream (OBS browser source): the page itself must not paint a background
  useEffect(() => {
    if (!transparent) return undefined;
    const els = [document.documentElement, document.body];
    const prev = els.map((e) => e.style.background);
    els.forEach((e) => { e.style.background = "transparent"; });
    return () => els.forEach((e, i) => { e.style.background = prev[i]; });
  }, [transparent]);

  if (me.token && screen?.status === "approved" && screen?.blackout && !active) {
    return <div className="fixed inset-0 bg-black tt-nocursor" data-testid="screen-page" data-blackout="true" />;
  }
  if (!me.token || !active) {
    return (
      <div className="fixed inset-0 bg-[#0A0F1A] flex items-center justify-center overflow-hidden select-none" data-testid="screen-page">
        <SpeedLines className="absolute right-0 bottom-10 w-[60vw] h-48 opacity-20" />
        {!me.token ? <NameForm initial={me.name} onDone={doAnnounce} error={removed ? t("screenRemoved") : err} />
          : <Standby me={{ ...me, short_code: screen?.short_code || me.short_code }} status={screen?.status === "approved" ? "unassigned" : screen?.status || "connecting"} connected={sock.connected} t={t} />}
        {identify && <IdentifyScreen me={{ name: me.name, short_code: screen?.short_code || me.short_code }} color={identify.color} />}
      </div>
    );
  }

  const viaDirect = fallback && dsock.connected && !!dirStateRef.current;
  const link = viaDirect ? dsock : sock;
  const s = viaDirect ? dirStateRef.current : stateRef.current;
  const off = link.offsetRef.current;
  linkRef.current = { s, off };
  const lost = !link.connected || now - link.lastMsgRef.current > LOST_AFTER_MS || !s;
  if (lost && lostSince.current === null) { lostSince.current = now; frozen.current = s ? remainingAt(s, now + off) : 0; }
  if (!lost) lostSince.current = null;
  let ms = s ? remainingAt(s, now + off) : frozen.current || 0;
  let overlay = null;
  let black = false;
  const mode = config.master.sync_loss_mode || "hold";
  const grace = (config.master.sync_loss_grace_s ?? 5) * 1000;
  if (lost) {
    const lostFor = now - lostSince.current;
    if (mode === "freeze" || !s) ms = frozen.current;
    if (mode === "warning") overlay = <Lost title={t("syncLost")} sub={formatTime(ms, "mss")} tone="yellow" />;
    else if (mode === "black") black = true;
    else if (mode === "hold" && lostFor > grace) { ms = s ? remainingAt(s, lostSince.current + grace + off) : frozen.current; overlay = <Lost title={t("syncLost")} sub={t("syncLostSub")} />; }
    else if (mode !== "hold") overlay = <div data-testid="display-sync-warning-banner" className="absolute top-0 inset-x-0 bg-[#DC2626] text-white text-center py-2 font-bold tracking-[0.2em] uppercase text-sm tt-pulse">{t("syncLost")}</div>;
  }
  const p = config.profile;
  return (
    <div className={`fixed inset-0 tt-nocursor select-none ${p.transparent_bg ? "bg-transparent" : "bg-black"}`} data-testid="screen-page" data-master-id={screen.master.id} data-rev={screen.rev} data-link={viaDirect ? "direct" : "registry"} data-sync-accuracy={link.accRef.current ?? ""}>
      <CountdownView profile={p} ms={ms} status={s?.status} durationMs={s?.duration_ms} blackout={black || s?.blackout || screen.blackout}
        eventName={config.master.event_name} logoSrc={assetUrl(base, p.logo_url) || "/logo.png"} clubLogoSrc={assetUrl(base, p.club_logo_url)} overlay={overlay} />
      {viaDirect && <div data-testid="screen-direct-indicator" title={t("directFallback")} className="absolute bottom-2 right-3 text-[10px] font-bold uppercase tracking-[0.25em] text-white/30">direct</div>}
      {identify && <IdentifyScreen me={{ name: me.name, short_code: screen.short_code }} color={identify.color} />}
    </div>
  );
}
