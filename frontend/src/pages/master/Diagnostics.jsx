import { useCallback, useEffect, useRef, useState } from "react";
import { Activity, Cpu, Database, Download, Gamepad2, Network, Pause, Play, Terminal } from "lucide-react";
import { useI18n } from "../../lib/i18n";
import { BACKEND, api } from "../../lib/api";
import { useMaster } from "./MasterContext";

const dur = (s) => {
  if (s == null) return "–";
  const d = Math.floor(s / 86400);
  const h = Math.floor((s % 86400) / 3600);
  const m = Math.floor((s % 3600) / 60);
  return d ? `${d}d ${h}h` : h ? `${h}h ${m}m` : `${m}m ${s % 60}s`;
};

const Stat = ({ label, value, tone, testId }) => (
  <div className="flex items-baseline justify-between gap-3 py-1.5 border-b border-[#E2E8F0] last:border-0">
    <span className="text-xs text-[#5A6E85] font-semibold uppercase tracking-wider">{label}</span>
    <span data-testid={testId} className={`font-bold tabular-nums text-sm text-right ${tone === "bad" ? "text-red-600" : tone === "warn" ? "text-[#E64C09]" : tone === "good" ? "text-green-700" : ""}`}>{value ?? "–"}</span>
  </div>
);

const Card = ({ icon: Icon, title, children, testId }) => (
  <div className="tt-card p-5" data-testid={testId}>
    <div className="flex items-center gap-2 mb-3"><Icon className="w-5 h-5 text-[#FF5E1A]" /><span className="tt-h1 text-base">{title}</span></div>
    {children}
  </div>
);

const ISSUE_TONE = { frozen: "bg-red-100 text-red-700", offline: "bg-red-100 text-red-700", sync: "bg-orange-100 text-orange-800", latency: "bg-yellow-100 text-yellow-800", stale: "bg-yellow-100 text-yellow-800" };
const LEVEL_TONE = { ERROR: "text-red-400", CRITICAL: "text-red-400", WARNING: "text-yellow-300", INFO: "text-white/80", DEBUG: "text-white/50" };

const Logs = () => {
  const { t } = useI18n();
  const [logs, setLogs] = useState([]);
  const [level, setLevel] = useState("");
  const [q, setQ] = useState("");
  const [live, setLive] = useState(true);
  const box = useRef(null);
  const load = useCallback(async () => {
    const { data } = await api.get("/diagnostics/logs", { params: { level, q, limit: 400 } });
    setLogs(data.logs);
  }, [level, q]);
  useEffect(() => {
    load();
    if (!live) return undefined;
    const iv = setInterval(load, 3000);
    return () => clearInterval(iv);
  }, [load, live]);
  useEffect(() => { if (live && box.current) box.current.scrollTop = box.current.scrollHeight; }, [logs, live]);
  const download = async () => {
    const { data } = await api.get("/diagnostics/logs/download", { responseType: "text" });
    const a = document.createElement("a");
    a.href = URL.createObjectURL(new Blob([data], { type: "text/plain" }));
    a.download = `talmtijd-log-${new Date().toISOString().slice(0, 19)}.txt`;
    a.click();
  };
  return (
    <Card icon={Terminal} title={t("logs")} testId="diag-logs-card">
      <div className="flex flex-wrap gap-2 mb-3">
        <select data-testid="diag-log-level-select" className="tt-input !w-auto !min-h-[40px]" value={level} onChange={(e) => setLevel(e.target.value)}>
          <option value="">{t("allLevels")}</option><option value="INFO">INFO+</option><option value="WARNING">WARNING+</option><option value="ERROR">ERROR+</option>
        </select>
        <input data-testid="diag-log-search-input" className="tt-input !w-56 !min-h-[40px]" placeholder={t("searchLogs")} value={q} onChange={(e) => setQ(e.target.value)} />
        <div className="flex-1" />
        <button data-testid="diag-log-live-toggle" className="tt-btn tt-btn-light tt-btn-sm" onClick={() => setLive((v) => !v)}>{live ? <Pause className="w-4 h-4" /> : <Play className="w-4 h-4" />}{live ? t("pauseLive") : t("resumeLive")}</button>
        <button data-testid="diag-log-download-button" className="tt-btn tt-btn-navy tt-btn-sm" onClick={download}><Download className="w-4 h-4" />{t("downloadLog")}</button>
      </div>
      <div ref={box} className="bg-[#0B1528] rounded-lg p-3 h-80 overflow-auto tt-scroll font-mono text-[11px] leading-relaxed" data-testid="diag-log-output">
        {logs.length === 0 && <div className="text-white/50">–</div>}
        {logs.map((l, i) => (
          <div key={i} className={LEVEL_TONE[l.level] || "text-white/80"}>
            <span className="text-white/40">{l.ts.slice(11, 19)}</span> <span className="font-bold">{l.level.padEnd(7)}</span> <span className="text-[#FF8A55]">{l.logger}</span> {l.message}
          </div>
        ))}
      </div>
    </Card>
  );
};

export default function Diagnostics() {
  const { t } = useI18n();
  const { sock } = useMaster();
  const [d, setD] = useState(null);
  useEffect(() => {
    let on = true;
    const load = () => api.get("/diagnostics").then((r) => on && setD(r.data)).catch(() => {});
    load();
    const iv = setInterval(load, 2000);
    return () => { on = false; clearInterval(iv); };
  }, []);
  if (!d) return <div className="tt-eyebrow" data-testid="diagnostics-loading">…</div>;
  const s = d.system;
  const tempTone = s.cpu_temp_c == null ? undefined : s.cpu_temp_c > 80 ? "bad" : s.cpu_temp_c > 70 ? "warn" : "good";
  const dsp = d.displays;
  return (
    <div className="space-y-6 tt-fade" data-testid="diagnostics-page">
      <div className="flex flex-wrap items-end gap-3">
        <div className="flex-1">
          <div className="tt-eyebrow">{t("tabDiag")}</div>
          <h1 className="tt-h1 text-4xl mt-1">{dsp.with_issues === 0 && d.database.ok ? t("allHealthy") : `${dsp.with_issues} ${t(dsp.with_issues === 1 ? "issueFound" : "issuesFound")}`}</h1>
        </div>
        <a data-testid="diag-api-docs-link" href={`${BACKEND}/api/docs`} target="_blank" rel="noreferrer" className="tt-btn tt-btn-light tt-btn-sm">API</a>
      </div>
      <div className="tt-rule" />
      <div className="grid md:grid-cols-2 xl:grid-cols-4 gap-5">
        <Card icon={Cpu} title={t("system")} testId="diag-system-card">
          <Stat label={t("version")} value={d.version} />
          <Stat label={t("hostname")} value={s.hostname?.slice(0, 22)} />
          <Stat label="OS" value={`${s.platform} ${s.machine}`} />
          {s.model && <Stat label="Model" value={s.model} />}
          <Stat label={t("appUptime")} value={dur(s.process_uptime_s)} testId="diag-app-uptime" />
          <Stat label={t("sysUptime")} value={dur(s.system_uptime_s)} />
          <Stat label="CPU" value={`${s.cpu_pct}% · ${s.cpu_count} cores`} />
          <Stat label={t("temperature")} value={s.cpu_temp_c != null ? `${s.cpu_temp_c} °C` : t("na")} tone={tempTone} testId="diag-cpu-temp" />
          <Stat label={t("memory")} value={`${s.mem_used_pct}% / ${s.mem_total_mb} MB`} tone={s.mem_used_pct > 90 ? "bad" : undefined} />
          {s.disk && <Stat label={t("disk")} value={`${s.disk.used_pct}% / ${s.disk.total_gb} GB`} tone={s.disk.used_pct > 90 ? "bad" : undefined} />}
        </Card>
        <Card icon={Database} title={t("database")} testId="diag-db-card">
          <Stat label={t("status")} value={d.database.ok ? "OK" : d.database.error} tone={d.database.ok ? "good" : "bad"} testId="diag-db-status" />
          <Stat label={t("type")} value={d.database.backend} />
          <Stat label={t("latency")} value={d.database.latency_ms != null ? `${d.database.latency_ms} ms` : "–"} />
          <div className="h-4" />
          <div className="flex items-center gap-2 mb-2"><Activity className="w-4 h-4 text-[#FF5E1A]" /><span className="tt-eyebrow">{t("connections")}</span></div>
          <Stat label={t("tabDisplays")} value={d.connections.displays} />
          <Stat label={t("controlClients")} value={d.connections.controls} />
          <Stat label={t("thisConsole")} value={sock.connected ? `±${sock.accRef.current ?? "–"} ms` : t("disconnected")} tone={sock.connected ? "good" : "bad"} />
        </Card>
        <Card icon={Network} title={t("network")} testId="diag-network-card">
          <Stat label="IP" value={d.network.ips.join(", ") || "–"} />
          <Stat label="HTTP" value={d.network.http_port} />
          <Stat label={t("masterId")} value={d.master_id} />
          <Stat label={t("discovery")} value={d.network.discovery_error || "OK"} tone={d.network.discovery_error ? "warn" : "good"} />
          <div className="tt-eyebrow mt-3 mb-1">{t("otherMasters")}</div>
          {d.network.peers.filter((p) => !p.self).length === 0 && <div className="text-xs text-[#5A6E85]">–</div>}
          {d.network.peers.filter((p) => !p.self).map((p) => (
            <div key={p.master_id + p.ip} className="text-xs font-semibold py-1" data-testid={`diag-peer-${p.master_id}`}>
              {p.master_name} · {p.event_name} <span className="font-mono text-[#5A6E85]">{p.master_id} @ {p.ip}</span>
              {p.master_id === d.master_id && <span className="ml-1 text-red-600">({t("dupId")})</span>}
            </div>
          ))}
        </Card>
        <Card icon={Gamepad2} title="Stream Deck" testId="diag-streamdeck-card">
          <Stat label={t("status")} value={d.streamdeck.devices.length ? t("deckConnected") : t("deckNone")} tone={d.streamdeck.devices.length ? "good" : undefined} />
          <Stat label="HID" value={d.streamdeck.available ? "OK" : t("unavailable")} tone={d.streamdeck.available ? "good" : "warn"} />
          {d.streamdeck.devices.map((x) => <Stat key={x.serial} label={x.deck_type} value={`${x.keys} · p${x.page + 1}`} />)}
          {d.streamdeck.error && <div className="text-[11px] text-[#5A6E85] mt-2 break-words">{d.streamdeck.error.slice(0, 160)}</div>}
          <div className="tt-eyebrow mt-4 mb-1">{t("clock")}</div>
          <Stat label={t("status")} value={t(`st_${d.timer.status}`)} />
          <Stat label="seq" value={d.timer.seq} />
        </Card>
      </div>

      <div className="tt-card p-5" data-testid="diag-displays-card">
        <div className="flex flex-wrap items-center gap-4 mb-3">
          <span className="tt-h1 text-base flex-1">{t("displayHealth")}</span>
          <span className="text-sm font-bold" data-testid="diag-displays-online">{dsp.online}/{dsp.total} {t("online")}</span>
          <span className="text-sm">{t("worstSync")}: <b className={dsp.worst_sync_ms > 100 ? "text-red-600" : ""}>{dsp.worst_sync_ms != null ? `±${dsp.worst_sync_ms} ms` : "–"}</b></span>
          <span className="text-sm">{t("avgLatency")}: <b>{dsp.avg_latency_ms != null ? `${dsp.avg_latency_ms} ms` : "–"}</b></span>
        </div>
        <div className="overflow-x-auto tt-scroll">
          <table className="w-full text-sm">
            <thead><tr className="text-left">{["name", "status", "ip", "latency", "syncAcc", "lastContact", "uptime", "temperature", "watchdog", "issues"].map((c) => <th key={c} className="tt-eyebrow px-3 py-2 border-b border-[#E2E8F0] whitespace-nowrap">{t(c)}</th>)}</tr></thead>
            <tbody>
              {dsp.items.map((x) => (
                <tr key={x.id} className="border-b border-[#E2E8F0] last:border-0" data-testid={`diag-display-row-${x.id}`}>
                  <td className="px-3 py-2 font-semibold">{x.name}</td>
                  <td className="px-3 py-2"><span className={`inline-block w-2.5 h-2.5 rounded-full mr-2 ${x.online ? "bg-green-500" : "bg-red-500"}`} />{x.online ? t("online") : t("offline")}</td>
                  <td className="px-3 py-2 font-mono text-xs">{x.ip || "–"}</td>
                  <td className="px-3 py-2 tabular-nums">{x.online && x.latency_ms != null ? `${x.latency_ms} ms` : "–"}</td>
                  <td className="px-3 py-2 tabular-nums">{x.online && x.sync_accuracy_ms != null ? `±${x.sync_accuracy_ms} ms` : "–"}</td>
                  <td className="px-3 py-2 text-xs">{x.last_contact ? new Date(x.last_contact).toLocaleTimeString() : "–"}</td>
                  <td className="px-3 py-2 text-xs">{x.online ? dur(x.uptime_s) : "–"}</td>
                  <td className="px-3 py-2 text-xs tabular-nums">{x.temperature != null ? `${x.temperature} °C` : t("na")}</td>
                  <td className="px-3 py-2 text-xs">{x.online && x.agent ? t("agentOn") : t("browserOnly")}{x.recoveries > 0 ? ` · ${x.recoveries}× ${t("recovered")}` : ""}</td>
                  <td className="px-3 py-2">
                    {x.issues.length === 0 ? <span className="text-green-700 font-bold text-xs">OK</span> :
                      x.issues.map((i) => <span key={i} className={`text-[10px] font-bold uppercase px-2 py-0.5 rounded-full mr-1 ${ISSUE_TONE[i]}`}>{t(`issue_${i}`)}</span>)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          {dsp.items.length === 0 && <div className="text-sm text-[#5A6E85] py-4">{t("noDisplays")}</div>}
        </div>
      </div>

      <div className="grid xl:grid-cols-[minmax(0,2fr)_minmax(0,1fr)] gap-5">
        <Logs />
        <Card icon={Activity} title={t("recentCommands")} testId="diag-commands-card">
          <ul className="space-y-1 max-h-[22rem] overflow-auto tt-scroll text-xs">
            {d.commands.length === 0 && <li className="text-[#5A6E85]">–</li>}
            {d.commands.map((c, i) => (
              <li key={i} className="flex gap-2 py-1 border-b border-[#E2E8F0] last:border-0">
                <span className="font-mono text-[#5A6E85]">{new Date(c.ts).toLocaleTimeString()}</span>
                <span className="font-bold uppercase flex-1">{c.command}{c.seconds != null ? ` ${c.seconds}` : ""}</span>
                <span className="text-[#5A6E85]">{c.source}</span>
              </li>
            ))}
          </ul>
        </Card>
      </div>
    </div>
  );
}
