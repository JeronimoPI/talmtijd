import { useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { toast } from "sonner";
import { ArrowDown, ArrowUp, Copy, Download, ExternalLink, KeyRound, Trash2, Upload } from "lucide-react";
import { Field, Section, Select, ToggleRow } from "../../components/Form";
import { LocalDisplay } from "./LocalDisplay";
import { useI18n } from "../../lib/i18n";
import { BACKEND, ROLE_KEY, api, errMsg } from "../../lib/api";
import { EVENTS, parseTime, secLabel } from "../../lib/time";
import { useMaster } from "./MasterContext";

const General = () => {
  const { t, lang, setLang } = useI18n();
  const { settings, setSettings, profiles } = useMaster();
  const [f, setF] = useState(settings);
  useEffect(() => setF(settings), [settings]);
  if (!f) return null;
  const set = (k, v) => setF((x) => ({ ...x, [k]: v }));
  const save = async () => {
    try {
      const { data } = await api.put("/settings", {
        master_name: f.master_name, event_name: f.event_name, language: f.language, auto_start_on_select: f.auto_start_on_select,
        sync_loss_mode: f.sync_loss_mode, sync_loss_grace_s: Number(f.sync_loss_grace_s), default_profile_id: f.default_profile_id, auto_recover: f.auto_recover !== false, screen_persistence: f.screen_persistence,
      });
      setSettings(data);
      if (data.language !== lang) setLang(data.language);
      toast.success(t("saved"));
    } catch (e) { toast.error(errMsg(e)); }
  };
  const evs = EVENTS.map((e) => [e.nl, e[lang]]);
  if (f.event_name && !EVENTS.some((e) => e.nl === f.event_name)) evs.push([f.event_name, f.event_name]);
  return (
    <Section title={t("general")}>
      <div className="grid sm:grid-cols-2 gap-4">
        <Field label={t("masterName")}><input data-testid="settings-master-name-input" className="tt-input" value={f.master_name} onChange={(e) => set("master_name", e.target.value)} /></Field>
        <Field label={t("masterId")}><input className="tt-input font-mono bg-[#F4F6F9]" value={f.master_id} readOnly data-testid="settings-master-id" /></Field>
        <Field label={t("eventName")}><Select testId="settings-event-select" value={f.event_name} onChange={(v) => set("event_name", v)} options={evs} /></Field>
        <Field label={`${t("eventName")} (vrij / custom)`}><input data-testid="settings-event-custom-input" className="tt-input" value={f.event_name} onChange={(e) => set("event_name", e.target.value)} /></Field>
        <Field label={t("language")}><Select testId="settings-language-select" value={f.language} onChange={(v) => set("language", v)} options={[["nl", "Nederlands"], ["en", "English"]]} /></Field>
        <Field label={t("defaultProfile")}><Select testId="settings-default-profile-select" value={f.default_profile_id} onChange={(v) => set("default_profile_id", v)} options={profiles.map((p) => [p.id, p.name])} /></Field>
        <Field label={t("syncLoss")}><Select testId="settings-sync-loss-select" value={f.sync_loss_mode} onChange={(v) => set("sync_loss_mode", v)} options={["hold", "continue", "freeze", "warning", "black"].map((m) => [m, t(`sl_${m}`)])} /></Field>
        {f.sync_loss_mode === "hold" && <Field label={t("grace")}><input data-testid="settings-grace-input" type="number" min={0} className="tt-input" value={f.sync_loss_grace_s} onChange={(e) => set("sync_loss_grace_s", e.target.value)} /></Field>}
      </div>
      <ToggleRow testId="settings-auto-start-switch" label={t("autoStart")} checked={f.auto_start_on_select} onChange={(v) => set("auto_start_on_select", v)} />
      <Field label={t("persistence")} className="mt-3"><Select testId="settings-persistence-select" value={f.screen_persistence || "remember"} onChange={(v) => set("screen_persistence", v)} options={["remember", "pool", "manual", "reapprove"].map((m) => [m, t(`p_${m}`)])} /></Field>
      <ToggleRow testId="settings-auto-recover-switch" label={t("autoRecover")} checked={f.auto_recover !== false} onChange={(v) => set("auto_recover", v)} />
      <button data-testid="settings-save-button" className="tt-btn tt-btn-orange mt-3" onClick={save}>{t("save")}</button>
    </Section>
  );
};

const Presets = () => {
  const { t } = useI18n();
  const { settings, setSettings } = useMaster();
  const [val, setVal] = useState("");
  const list = settings?.presets || [];
  const push = async (presets) => { setSettings((await api.put("/settings", { presets })).data); };
  const move = (i, d) => { const c = [...list]; [c[i], c[i + d]] = [c[i + d], c[i]]; push(c); };
  const add = () => { const s = parseTime(val); if (s > 0 && !list.includes(s)) { push([...list, s]); setVal(""); } };
  return (
    <Section title={t("presetsManage")}>
      <ul className="space-y-2" data-testid="settings-presets-list">
        {list.map((s, i) => (
          <li key={s} className="flex items-center gap-2 bg-[#F4F6F9] rounded-lg px-3 py-2" data-testid={`settings-preset-${s}`}>
            <span className="tt-display font-black text-lg flex-1 tabular-nums">{secLabel(s)}</span>
            <button data-testid={`settings-preset-up-${s}`} className="tt-btn tt-btn-light tt-btn-sm !px-2.5" disabled={i === 0} onClick={() => move(i, -1)}><ArrowUp className="w-4 h-4" /></button>
            <button data-testid={`settings-preset-down-${s}`} className="tt-btn tt-btn-light tt-btn-sm !px-2.5" disabled={i === list.length - 1} onClick={() => move(i, 1)}><ArrowDown className="w-4 h-4" /></button>
            <button data-testid={`settings-preset-delete-${s}`} className="tt-btn tt-btn-light tt-btn-sm !px-2.5" onClick={() => push(list.filter((x) => x !== s))}><Trash2 className="w-4 h-4 text-red-600" /></button>
          </li>
        ))}
      </ul>
      <div className="flex gap-2 mt-3">
        <input data-testid="settings-preset-add-input" className="tt-input font-mono" placeholder="m:ss" value={val} onChange={(e) => setVal(e.target.value)} onKeyDown={(e) => e.key === "Enter" && add()} />
        <button data-testid="settings-preset-add-button" className="tt-btn tt-btn-navy tt-btn-sm" onClick={add}>{t("add")}</button>
      </div>
    </Section>
  );
};

const OperatorPin = () => {
  const { t } = useI18n();
  const { settings, loadSettings } = useMaster();
  const [pin, setPin] = useState("");
  const save = async () => { try { await api.post("/settings/operator-pin", { pin }); setPin(""); await loadSettings(); toast.success(t("saved")); } catch (e) { toast.error(errMsg(e)); } };
  const regen = async () => { await api.post("/settings/joinkey/regenerate"); await loadSettings(); toast.success(t("saved")); };
  return (
    <Section title={t("operatorPin")}>
      <div className="text-sm mb-2" data-testid="settings-operator-pin-state">{settings?.operator_pin_enabled ? "✓" : "–"} {t("operatorPinHint")}</div>
      <div className="flex gap-2">
        <input data-testid="settings-operator-pin-input" type="password" inputMode="numeric" className="tt-input" value={pin} onChange={(e) => setPin(e.target.value.replace(/\D/g, ""))} />
        <button data-testid="settings-operator-pin-save" className="tt-btn tt-btn-navy tt-btn-sm" onClick={save}>{t("save")}</button>
      </div>
      <div className="tt-eyebrow mt-5 mb-1">{t("joinKey")}</div>
      <div className="flex gap-2">
        <input readOnly className="tt-input font-mono text-xs bg-[#F4F6F9]" value={settings?.master_join_key || ""} data-testid="settings-join-key" />
        <button data-testid="settings-join-key-regenerate" className="tt-btn tt-btn-light tt-btn-sm whitespace-nowrap" onClick={regen}>{t("regenerate")}</button>
      </div>
    </Section>
  );
};

const Pin = () => {
  const { t } = useI18n();
  const [cur, setCur] = useState("");
  const [nw, setNw] = useState("");
  const save = async () => {
    try { await api.post("/settings/pin", { current_pin: cur, new_pin: nw }); setCur(""); setNw(""); toast.success(t("saved")); } catch (e) { toast.error(errMsg(e)); }
  };
  return (
    <Section title={t("pinChange")}>
      <div className="grid sm:grid-cols-2 gap-4">
        <Field label={t("currentPin")}><input data-testid="settings-current-pin-input" type="password" inputMode="numeric" className="tt-input" value={cur} onChange={(e) => setCur(e.target.value)} /></Field>
        <Field label={t("newPin")}><input data-testid="settings-new-pin-input" type="password" inputMode="numeric" className="tt-input" value={nw} onChange={(e) => setNw(e.target.value.replace(/\D/g, ""))} /></Field>
      </div>
      <button data-testid="settings-pin-save-button" className="tt-btn tt-btn-navy tt-btn-sm mt-3" disabled={!cur || nw.length < 4} onClick={save}><KeyRound className="w-4 h-4" />{t("save")}</button>
    </Section>
  );
};

const ApiAndBackup = () => {
  const { t } = useI18n();
  const nav = useNavigate();
  const { settings, setSettings, loadProfiles, loadSettings } = useMaster();
  const ref = useRef();
  const regen = async () => { const { data } = await api.post("/settings/apikey/regenerate"); setSettings({ ...settings, api_key: data.api_key }); };
  const download = async () => {
    const { data } = await api.get("/backup");
    const a = document.createElement("a");
    a.href = URL.createObjectURL(new Blob([JSON.stringify(data, null, 2)], { type: "application/json" }));
    a.download = `talmtijd-backup-${new Date().toISOString().slice(0, 10)}.json`;
    a.click();
  };
  const restore = async (file) => {
    try { await api.post("/restore", JSON.parse(await file.text())); await loadSettings(); await loadProfiles(); toast.success(t("restored")); } catch (e) { toast.error(errMsg(e)); }
  };
  const changeRole = () => { localStorage.removeItem(ROLE_KEY); nav("/?choose=1"); };
  return (
    <>
      <Section title={t("apiKey")}>
        <div className="flex gap-2">
          <input data-testid="settings-api-key" readOnly className="tt-input font-mono text-xs bg-[#F4F6F9]" value={settings?.api_key || ""} />
          <button data-testid="settings-api-key-copy" className="tt-btn tt-btn-light tt-btn-sm" onClick={() => { navigator.clipboard?.writeText(settings.api_key); toast.success(t("copy")); }}><Copy className="w-4 h-4" /></button>
          <button data-testid="settings-api-key-regenerate" className="tt-btn tt-btn-light tt-btn-sm whitespace-nowrap" onClick={regen}>{t("regenerate")}</button>
        </div>
        <pre className="mt-3 text-xs bg-[#0B1528] text-white/90 rounded-lg p-3 overflow-x-auto tt-scroll">{`curl -X POST ${BACKEND}/api/timer/command \\\n  -H "X-API-Key: <key>" -H "Content-Type: application/json" \\\n  -d '{"command":"start"}'`}</pre>
        <a data-testid="settings-api-docs-link" href={`${BACKEND}/api/docs`} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 mt-3 text-sm font-bold text-[#E64C09]"><ExternalLink className="w-4 h-4" />{t("apiDocs")}</a>
      </Section>
      <Section title={t("backup")}>
        <div className="flex flex-wrap gap-2">
          <button data-testid="settings-backup-download" className="tt-btn tt-btn-navy tt-btn-sm" onClick={download}><Download className="w-4 h-4" />{t("download")}</button>
          <button data-testid="settings-backup-restore" className="tt-btn tt-btn-light tt-btn-sm" onClick={() => ref.current.click()}><Upload className="w-4 h-4" />{t("restore")}</button>
          <input ref={ref} type="file" accept="application/json" className="hidden" onChange={(e) => e.target.files[0] && restore(e.target.files[0])} />
        </div>
      </Section>
      <Section title={t("device")}>
        <button data-testid="settings-change-role-button" className="tt-btn tt-btn-light tt-btn-sm" onClick={changeRole}>{t("changeRole")}</button>
      </Section>
    </>
  );
};

export default function Settings() {
  const { t } = useI18n();
  return (
    <div className="space-y-5 tt-fade" data-testid="settings-page">
      <div><div className="tt-eyebrow">{t("tabSettings")}</div><h1 className="tt-h1 text-4xl mt-1">{t("tabSettings")}</h1></div>
      <div className="grid xl:grid-cols-2 gap-6 items-start">
        <div className="space-y-6"><General /><Pin /><OperatorPin /></div>
        <div className="space-y-6"><LocalDisplay /><Presets /><ApiAndBackup /></div>
      </div>
    </div>
  );
}
