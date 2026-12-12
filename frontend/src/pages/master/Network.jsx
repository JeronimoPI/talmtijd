import { useCallback, useEffect, useState } from "react";
import { toast } from "sonner";
import { Cable, Globe, Monitor, Radio, Router, Save, Server, ShieldCheck, Upload, Wifi } from "lucide-react";
import { Field, Section, ToggleRow } from "../../components/Form";
import { QrCode } from "../../components/QrCode";
import { useI18n } from "../../lib/i18n";
import { api, errMsg } from "../../lib/api";

const MODES = [["existing", Router], ["ap", Radio], ["remote", ShieldCheck]];
const netErr = (t, e) => { const d = String(e?.response?.data?.detail || ""); const k = `ne_${d.split(":")[0]}`; const tr = t(k); return tr !== k ? `${tr}${d.includes(":") ? ` (${d.split(":").slice(1).join(":")})` : ""}` : errMsg(e); };

const Stat = ({ icon: Icon, label, value, tone = "", tid }) => (
  <div className="tt-card p-4" data-testid={tid}>
    <div className="tt-eyebrow flex items-center gap-1.5"><Icon className="w-3.5 h-3.5" />{label}</div>
    <div className={`mt-1.5 font-bold text-sm break-words ${tone}`}>{value}</div>
  </div>
);

const ifaceText = (t, list) => (list.length ? list.map((i) => `${i.name}: ${i.up ? (i.ipv4[0]?.ip || t("noAddress")) : t("linkDown")}`).join(" · ") : t("notPresent"));

const StatusGrid = ({ st, t }) => {
  const by = (k) => st.interfaces.filter((i) => i.kind === k);
  return (
    <div className="grid sm:grid-cols-2 xl:grid-cols-4 gap-3" data-testid="network-status-grid">
      <Stat tid="net-stat-mode" icon={Router} label={t("netMode")} value={t(`nm_${st.mode}`)} />
      <Stat tid="net-stat-master-ip" icon={Server} label={t("masterIp")} value={st.master_ips.join(", ") || "–"} />
      <Stat tid="net-stat-registry" icon={Server} label={t("registryIp")} value={st.registry.self ? `${t("thisMaster")} (${st.master_ips[0] || "–"}) · ${st.registry.connected_masters} ${t("extraMasters")}` : st.registry.url} />
      <Stat tid="net-stat-displays" icon={Monitor} label={t("connectedDisplays")} value={`${st.displays.online}/${st.displays.total} · ${st.displays.avg_latency_ms != null ? `${t("avgLatency")} ${st.displays.avg_latency_ms} ms (max ${st.displays.max_latency_ms})` : t("noLatency")}`} />
      <Stat tid="net-stat-ethernet" icon={Cable} label="Ethernet" value={ifaceText(t, by("ethernet"))} />
      <Stat tid="net-stat-wifi" icon={Wifi} label="WiFi" value={ifaceText(t, by("wifi"))} />
      <Stat tid="net-stat-ap" icon={Radio} label={t("accessPoint")} value={st.ap_active == null ? t("apUnknown") : st.ap_active ? `${t("active")} · ${st.config.ap.ssid}` : t("inactive")} tone={st.ap_active ? "text-green-700" : ""} />
      <Stat tid="net-stat-internet" icon={Globe} label={t("internet")} value={st.internet ? t("internetYes") : t("internetNo")} tone="text-[#5A6E85]" />
    </div>
  );
};

const RegistrationCard = ({ st, t }) => {
  const bases = [...st.urls.by_ip, ...(st.urls.mdns ? [st.urls.mdns] : []), st.urls.current].filter((v, i, a) => a.indexOf(v) === i);
  const [base, setBase] = useState(bases[0]);
  return (
    <Section title={t("screenRegistration")}>
      <div className="flex flex-wrap gap-5 items-start" data-testid="net-registration">
        <QrCode value={`${base}/screen`} testId="net-screen-qr" />
        <div className="space-y-3 flex-1 min-w-[16rem]">
          <Field label={t("addressForQr")}>
            <select data-testid="net-qr-base-select" className="tt-input" value={base} onChange={(e) => setBase(e.target.value)}>{bases.map((b) => <option key={b} value={b}>{b}</option>)}</select>
          </Field>
          <div><div className="tt-eyebrow">{t("screenUrl")}</div><div className="font-mono font-bold text-lg break-all" data-testid="net-screen-url">{base}/screen</div></div>
          <div><div className="tt-eyebrow">{t("adminUrl")}</div><div className="font-mono text-sm break-all" data-testid="net-admin-url">{base}/admin</div></div>
          {st.mode === "ap" || st.ap_active ? <div className="text-sm" data-testid="net-ap-join">{t("joinWifi")} <b>{st.config.ap.ssid}</b> · {t("wifiPassword")}: <b className="font-mono">{st.config.ap.password}</b></div> : null}
          <p className="text-xs text-[#5A6E85]">{t("mdnsHint")}</p>
        </div>
      </div>
    </Section>
  );
};

const Input = ({ tid, value, onChange, ...p }) => <input data-testid={tid} className="tt-input" value={value ?? ""} onChange={(e) => onChange(e.target.value)} {...p} />;

const ApFields = ({ ap, set, t }) => (
  <div className="grid sm:grid-cols-2 xl:grid-cols-4 gap-4" data-testid="net-ap-fields">
    <Field label="SSID"><Input tid="net-ap-ssid" value={ap.ssid} maxLength={32} onChange={(v) => set("ssid", v)} /></Field>
    <Field label={t("wifiPassword")}><Input tid="net-ap-password" value={ap.password} maxLength={63} onChange={(v) => set("password", v)} /></Field>
    <Field label={t("staticIp")}><Input tid="net-ap-ip" value={ap.ip} onChange={(v) => set("ip", v)} /></Field>
    <Field label={t("subnetMask")}><Input tid="net-ap-netmask" value={ap.netmask} onChange={(v) => set("netmask", v)} /></Field>
    <Field label={t("dhcpStart")}><Input tid="net-ap-dhcp-start" value={ap.dhcp_start} onChange={(v) => set("dhcp_start", v)} /></Field>
    <Field label={t("dhcpEnd")}><Input tid="net-ap-dhcp-end" value={ap.dhcp_end} onChange={(v) => set("dhcp_end", v)} /></Field>
    <Field label={t("wifiChannel")}><select data-testid="net-ap-channel" className="tt-input" value={ap.channel} onChange={(e) => set("channel", Number(e.target.value))}>{Array.from({ length: 13 }, (_, i) => i + 1).map((c) => <option key={c} value={c}>{c}</option>)}</select></Field>
    <Field label={t("wifiInterface")}><Input tid="net-ap-interface" value={ap.interface} onChange={(v) => set("interface", v)} /></Field>
  </div>
);

const ExistingFields = ({ ex, set, t }) => (
  <div className="grid sm:grid-cols-2 xl:grid-cols-4 gap-4" data-testid="net-existing-fields">
    <Field label={t("wifiNetwork")}><Input tid="net-ex-ssid" value={ex.wifi_ssid} placeholder={t("optional")} onChange={(v) => set("wifi_ssid", v)} /></Field>
    <Field label={t("wifiPassword")}><Input tid="net-ex-password" type="password" value={ex.wifi_password} placeholder={ex.has_wifi_password ? "••••••• (" + t("unchanged") + ")" : ""} onChange={(v) => set("wifi_password", v)} /></Field>
    <Field label="Ethernet"><select data-testid="net-ex-eth-method" className="tt-input" value={ex.eth_method} onChange={(e) => set("eth_method", e.target.value)}><option value="auto">DHCP</option><option value="manual">{t("staticIp")}</option></select></Field>
    {ex.eth_method === "manual" && <>
      <Field label={t("staticIp")}><Input tid="net-ex-eth-ip" value={ex.eth_ip} onChange={(v) => set("eth_ip", v)} /></Field>
      <Field label={t("subnetMask")}><Input tid="net-ex-eth-netmask" value={ex.eth_netmask} onChange={(v) => set("eth_netmask", v)} /></Field>
      <Field label="Gateway"><Input tid="net-ex-eth-gateway" value={ex.eth_gateway} placeholder={t("optional")} onChange={(v) => set("eth_gateway", v)} /></Field>
      <Field label="DNS"><Input tid="net-ex-eth-dns" value={ex.eth_dns} placeholder={t("optional")} onChange={(v) => set("eth_dns", v)} /></Field>
    </>}
  </div>
);

const RemoteFields = ({ cfg, setCfg, reload, t }) => {
  const upload = async (f) => {
    const fd = new FormData(); fd.append("file", f);
    try { await api.post("/network/wireguard", fd); toast.success(t("saved")); setCfg((c) => ({ ...c, remote: { ...c.remote, wg_config_present: true } })); reload(); } catch (e) { toast.error(netErr(t, e)); }
  };
  return (
    <div className="space-y-3" data-testid="net-remote-fields">
      <p className="text-sm text-[#5A6E85]">{t("remoteHint")}</p>
      <label className="tt-btn tt-btn-light tt-btn-sm cursor-pointer w-fit"><Upload className="w-4 h-4" />{t("uploadWg")}
        <input data-testid="net-wg-upload" type="file" accept=".conf,text/plain" className="hidden" onChange={(e) => e.target.files[0] && upload(e.target.files[0])} /></label>
      <div className="text-sm" data-testid="net-wg-status">{cfg.remote.wg_config_present ? t("wgPresent") : t("wgMissing")}</div>
      <ToggleRow testId="net-wg-enabled" label={t("wgEnable")} checked={cfg.remote.wg_enabled} onChange={(v) => setCfg({ ...cfg, remote: { ...cfg.remote, wg_enabled: v } })} />
    </div>
  );
};

const ConfigCard = ({ st, reload, t }) => {
  const [cfg, setCfg] = useState(() => ({ ...st.config, existing: { ...st.config.existing, wifi_password: "" } }));
  const sec = (k) => (f, v) => setCfg((c) => ({ ...c, [k]: { ...c[k], [f]: v } }));
  const save = async () => {
    try { await api.put("/network/config", cfg); toast.success(t("saved")); reload(); return true; } catch (e) { toast.error(netErr(t, e)); return false; }
  };
  const apply = async (action) => {
    if (action === "apply" && !(await save())) return;
    if (!window.confirm(t("netApplyConfirm"))) return;
    try { await api.post("/network/apply", { action, confirm: true }); toast.success(t("netApplied")); } catch (e) { toast.error(netErr(t, e)); }
    reload();
  };
  return (
    <Section title={t("netConfig")}>
      <div className="grid sm:grid-cols-3 gap-3 mb-5">
        {MODES.map(([m, Icon]) => (
          <button key={m} data-testid={`net-mode-${m}`} onClick={() => setCfg({ ...cfg, mode: m })}
            className={`rounded-xl border-2 p-4 text-left transition-colors ${cfg.mode === m ? "border-[#FF5E1A] bg-[#FF5E1A]/5" : "border-[#E2E8F0] hover:border-[#0B1528]/30"}`}>
            <div className="flex items-center gap-2 font-bold"><Icon className="w-5 h-5 text-[#FF5E1A]" />{t(`nm_${m}`)}</div>
            <div className="text-xs text-[#5A6E85] mt-1">{t(`nmh_${m}`)}</div>
          </button>
        ))}
      </div>
      {cfg.mode !== "ap" && <ExistingFields ex={cfg.existing} set={sec("existing")} t={t} />}
      {cfg.mode === "remote" && <div className="mt-5"><RemoteFields cfg={cfg} setCfg={setCfg} reload={reload} t={t} /></div>}
      <div className="tt-eyebrow mt-6 mb-3">{t("accessPoint")}</div>
      <ApFields ap={cfg.ap} set={sec("ap")} t={t} />
      {cfg.mode !== "ap" && <ToggleRow testId="net-fallback-ap" label={t("fallbackAp")} checked={cfg.fallback_ap} onChange={(v) => setCfg({ ...cfg, fallback_ap: v })} />}
      <div className="flex flex-wrap gap-2 mt-5">
        <button data-testid="net-save-button" className="tt-btn tt-btn-light" onClick={save}><Save className="w-4 h-4" />{t("save")}</button>
        <button data-testid="net-apply-button" className="tt-btn tt-btn-orange" disabled={!st.can_apply} onClick={() => apply("apply")}>{t("netApply")}</button>
        <button data-testid="net-ap-on-button" className="tt-btn tt-btn-navy" disabled={!st.can_apply} onClick={() => apply("ap-on")}>{t("apOn")}</button>
        <button data-testid="net-ap-off-button" className="tt-btn tt-btn-light" disabled={!st.can_apply} onClick={() => apply("ap-off")}>{t("apOff")}</button>
      </div>
      {!st.can_apply && <p className="text-sm text-[#5A6E85] mt-3" data-testid="net-apply-unavailable">{t("netNotAvailable")} {t(`nr_${st.reason}`)}</p>}
      {st.last_apply && <pre data-testid="net-last-apply" className="mt-3 bg-[#0B1528] text-white/90 rounded-lg p-3 text-xs overflow-x-auto tt-scroll whitespace-pre-wrap">{st.last_apply.output}</pre>}
    </Section>
  );
};

export default function Network() {
  const { t } = useI18n();
  const [st, setSt] = useState(null);
  const load = useCallback(() => api.get("/network/status").then((r) => setSt(r.data)).catch((e) => toast.error(errMsg(e))), []);
  useEffect(() => { load(); const iv = setInterval(load, 5000); return () => clearInterval(iv); }, [load]);
  if (!st) return <div className="tt-eyebrow" data-testid="network-loading">…</div>;
  return (
    <div className="space-y-5 tt-fade" data-testid="network-page">
      <div>
        <div className="tt-eyebrow">{t("tabNetwork")}</div>
        <h1 className="tt-h1 text-4xl mt-1">{t("offlineTitle")}</h1>
        <p className="text-sm text-[#5A6E85] mt-2 max-w-3xl">{t("offlineSub")}</p>
      </div>
      <StatusGrid st={st} t={t} />
      <RegistrationCard key={st.urls.by_ip.join()} st={st} t={t} />
      <ConfigCard key={st.config.mode} st={st} reload={load} t={t} />
    </div>
  );
}
