import { useState } from "react";
import { Eye, EyeOff, Pause, Play, RotateCcw, RotateCw, Square, StepForward } from "lucide-react";
import { CountdownView } from "../../components/CountdownView";
import { useNow } from "../../hooks/useSyncSocket";
import { useI18n } from "../../lib/i18n";
import { BACKEND, assetUrl } from "../../lib/api";
import { parseTime, remainingAt, secLabel } from "../../lib/time";
import { useMaster } from "./MasterContext";
import { GroupQuickBlackout } from "./GroupQuickBlackout";

const STATUS_STYLE = {
  running: "bg-green-600 text-white", paused: "bg-[#FFD000] text-[#0B1528]",
  finished: "bg-[#DC2626] text-white", stopped: "bg-[#0B1528]/10 text-[#0B1528]",
};

const FALLBACK_PROFILE = { bg_color: "#000000", text_color: "#FFFFFF", warn_color: "#FFD000", end_color: "#FF2A2A", warn_threshold_s: 15, font_family: "Chivo", font_weight: 900, font_size_pct: 100, align: "center", margin_pct: 4, format: "mss", end_behavior: "hold" };

const ClockPreview = () => {
  const { t } = useI18n();
  const { state, sock, profiles, settings } = useMaster();
  const now = useNow(100);
  const profile = profiles.find((p) => p.id === settings?.default_profile_id) || profiles[0] || FALLBACK_PROFILE;
  const ms = remainingAt(state, now + sock.offsetRef.current);
  return (
    <div className="tt-card overflow-hidden">
      <div className="flex items-center justify-between px-5 py-3 border-b border-[#E2E8F0]">
        <div className="tt-eyebrow">{settings?.event_name}</div>
        <span data-testid="timer-status-pill" className={`px-3 py-1 rounded-full text-xs font-bold uppercase tracking-[0.15em] ${STATUS_STYLE[state?.status || "stopped"]}`}>
          {t(`st_${state?.status || "stopped"}`)}{state?.blackout ? ` · ${t("blackout")}` : ""}
        </span>
      </div>
      <div className="h-[30vh] min-h-[200px] max-h-[340px] bg-black relative" data-testid="master-timer-display-preview">
        {profile && state && (
          <CountdownView profile={{ ...profile, orientation: "landscape" }} ms={ms} status={state.status} durationMs={state.duration_ms}
            eventName={settings?.event_name} logoSrc={assetUrl(BACKEND, profile.logo_url) || "/logo.png"} clubLogoSrc={assetUrl(BACKEND, profile.club_logo_url)} testId="master-preview-clock" />
        )}
        {state?.blackout && <div className="absolute inset-0 flex items-center justify-center text-white/40 tt-eyebrow !text-white/50">{t("blackout")}</div>}
      </div>
    </div>
  );
};

const Transport = () => {
  const { t } = useI18n();
  const { state, command } = useMaster();
  const st = state?.status;
  const B = ({ cmd, label, icon: Icon, cls = "tt-btn-light", disabled, tid }) => (
    <button data-testid={tid} className={`tt-btn ${cls} min-h-[76px] text-base`} disabled={disabled} onClick={() => command(cmd)}>
      <Icon className="w-5 h-5" strokeWidth={3} /> {label}
    </button>
  );
  return (
    <div className="grid grid-cols-2 sm:grid-cols-3 gap-3">
      <B tid="timer-start-button" cmd="start" label={t("start")} icon={Play} cls="tt-btn-orange col-span-2 sm:col-span-1 text-xl" disabled={st === "running"} />
      <B tid="timer-pause-button" cmd="pause" label={t("pause")} icon={Pause} cls="tt-btn-navy" disabled={st !== "running"} />
      <B tid="timer-resume-button" cmd="resume" label={t("resume")} icon={StepForward} disabled={st !== "paused"} />
      <B tid="timer-stop-button" cmd="stop" label={t("stop")} icon={Square} />
      <B tid="timer-reset-button" cmd="reset" label={t("reset")} icon={RotateCcw} />
      <B tid="timer-restart-button" cmd="restart" label={t("restart")} icon={RotateCw} />
    </div>
  );
};

const Presets = () => {
  const { t } = useI18n();
  const { state, settings, command } = useMaster();
  const [custom, setCustom] = useState("");
  const setCustomTime = () => {
    const s = parseTime(custom);
    if (s > 0) { command("set", s); setCustom(""); }
  };
  return (
    <div className="tt-card p-5">
      <div className="tt-eyebrow mb-3">{t("presets")}</div>
      <div className="grid grid-cols-3 sm:grid-cols-5 gap-2">
        {(settings?.presets || []).map((s) => (
          <button key={s} data-testid={`preset-${s}s-button`} onClick={() => command("select", s)}
            className={`tt-btn tt-btn-light text-xl tabular-nums ${state?.duration_ms === s * 1000 ? "tt-btn-sel" : ""}`}>{secLabel(s)}</button>
        ))}
      </div>
      <div className="flex gap-2 mt-4">
        <input data-testid="custom-time-input" className="tt-input text-lg font-mono" placeholder={t("customTime")} value={custom}
          onChange={(e) => setCustom(e.target.value.replace(/[^\d:]/g, ""))} onKeyDown={(e) => e.key === "Enter" && setCustomTime()} />
        <button data-testid="custom-time-set-button" className="tt-btn tt-btn-navy" onClick={setCustomTime}>{t("setTime")}</button>
      </div>
    </div>
  );
};

const Adjust = () => {
  const { t } = useI18n();
  const { state, command } = useMaster();
  return (
    <div className="tt-card p-5">
      <div className="tt-eyebrow mb-3">{t("adjust")}</div>
      <div className="grid grid-cols-3 sm:grid-cols-6 gap-2">
        {[-10, -5, -1, 1, 5, 10].map((d) => (
          <button key={d} data-testid={d < 0 ? `timer-sub-${-d}s-button` : `timer-add-${d}s-button`} onClick={() => command("adjust", d)} className="tt-btn tt-btn-light text-lg tabular-nums">
            {d > 0 ? `+${d}` : d}
          </button>
        ))}
      </div>
      <div className="grid grid-cols-2 gap-2 mt-3">
        <button data-testid="timer-blackout-toggle" onClick={() => command("blackout")} className={`tt-btn ${state?.blackout ? "bg-[#DC2626] text-white" : "tt-btn-navy"}`}>
          <EyeOff className="w-5 h-5" /> {t("blackout")}
        </button>
        <button data-testid="timer-show-button" onClick={() => command("show")} className="tt-btn tt-btn-light"><Eye className="w-5 h-5" /> {t("show")}</button>
      </div>
    </div>
  );
};

const SideStatus = () => {
  const { t } = useI18n();
  const { displays, deck } = useMaster();
  return (
    <div className="tt-card p-5 space-y-4" data-testid="control-side-status">
      <div>
        <div className="tt-eyebrow mb-2">{t("tabDisplays")}</div>
        {displays.length === 0 && <div className="text-sm text-[#5A6E85]">{t("noDisplays")}</div>}
        <ul className="space-y-1.5 max-h-64 overflow-auto tt-scroll">
          {displays.map((d) => (
            <li key={d.id} className="flex items-center gap-2 text-sm font-semibold" data-testid={`control-display-${d.id}`}>
              <span className={`w-2.5 h-2.5 rounded-full ${d.online ? "bg-green-500" : "bg-red-500"}`} />
              <span className="flex-1 truncate">{d.name}</span>
              <span className="text-xs text-[#5A6E85] tabular-nums">{!d.online ? t("offline") : d.sync_accuracy_ms != null ? `±${d.sync_accuracy_ms} ms` : t("online")}</span>
            </li>
          ))}
        </ul>
      </div>
      <div className="tt-rule" />
      <GroupQuickBlackout />
      <div className="tt-rule" />
      <div>
        <div className="tt-eyebrow mb-2">Stream Deck</div>
        <div className="text-sm font-semibold" data-testid="control-streamdeck-status">
          {deck?.devices?.length ? deck.devices.map((d) => `${d.deck_type} (${d.keys})`).join(", ") : t("deckNone")}
        </div>
      </div>
    </div>
  );
};

export default function Control() {
  const { t } = useI18n();
  return (
    <div className="grid lg:grid-cols-[1fr_320px] gap-6 tt-fade" data-testid="control-page">
      <div className="space-y-6">
        <ClockPreview />
        <Transport />
        <div className="grid xl:grid-cols-2 gap-6">
          <Presets />
          <Adjust />
        </div>
        <p className="text-xs text-[#5A6E85]">{t("disclaimer")}</p>
      </div>
      <SideStatus />
    </div>
  );
}
