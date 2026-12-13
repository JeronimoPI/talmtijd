import { useEffect, useRef, useState } from "react";
import { toast } from "sonner";
import { Copy, Plus, Star, Trash2, Upload } from "lucide-react";
import { Slider } from "../../components/ui/slider";
import { CountdownView } from "../../components/CountdownView";
import { ColorField, Field, Section, Select, ToggleRow } from "../../components/Form";
import { useNow } from "../../hooks/useSyncSocket";
import { useI18n } from "../../lib/i18n";
import { BACKEND, api, assetUrl, errMsg } from "../../lib/api";
import { FONT_STACKS, RESOLUTIONS } from "../../lib/time";
import { useMaster } from "./MasterContext";
import { LayoutEditor } from "./LayoutEditor";
import { StreamStyles } from "./StreamStyles";
import { LAYOUT_DEFAULTS, layoutOf } from "../../lib/layout";

const LogoUpload = ({ label, value, onChange, testId }) => {
  const ref = useRef();
  const { t } = useI18n();
  const upload = async (file) => {
    const fd = new FormData();
    fd.append("file", file);
    try { onChange((await api.post("/files", fd)).data.url); } catch (e) { toast.error(errMsg(e)); }
  };
  return (
    <Field label={label}>
      <div className="flex items-center gap-2">
        <div className="h-12 w-20 rounded-lg border-2 border-[#E2E8F0] bg-white flex items-center justify-center overflow-hidden">
          <img src={assetUrl(BACKEND, value) || "/logo.png"} alt="" className="max-h-full max-w-full object-contain" />
        </div>
        <button type="button" data-testid={testId} className="tt-btn tt-btn-light tt-btn-sm" onClick={() => ref.current.click()}><Upload className="w-4 h-4" />{t("upload")}</button>
        {value && <button type="button" className="tt-btn tt-btn-light tt-btn-sm" onClick={() => onChange("")}><Trash2 className="w-4 h-4" /></button>}
        <input ref={ref} type="file" accept="image/*" className="hidden" onChange={(e) => e.target.files[0] && upload(e.target.files[0])} />
      </div>
    </Field>
  );
};

const CHECKER = { backgroundColor: "#8A94A6", backgroundImage: "linear-gradient(45deg,#6B7486 25%,transparent 25%,transparent 75%,#6B7486 75%),linear-gradient(45deg,#6B7486 25%,transparent 25%,transparent 75%,#6B7486 75%)", backgroundSize: "24px 24px", backgroundPosition: "0 0,12px 12px" };

const StreamHint = ({ t }) => (
  <div className="rounded-xl bg-[#F4F6F9] p-3 text-xs mt-2" data-testid="profile-stream-hint">
    <div className="font-bold mb-1">{t("streamHowTo")}</div>
    <div className="text-[#5A6E85]">{t("streamHint")}</div>
    <pre className="mt-2 bg-[#0B1528] text-white/90 rounded-lg p-2 overflow-x-auto tt-scroll">{`${window.location.origin}/screen?name=Livestream`}</pre>
  </div>
);

const VIDEO_BG = { backgroundImage: "url('/stream-sample.jpg')", backgroundSize: "cover", backgroundPosition: "center" };
const STEP = { time: 2, progress: 0.5 };

// Selected element + size buttons + keyboard nudging for drag editing
const DragBar = ({ profile, sel, setSel, set, t }) => {
  const L = layoutOf(profile);
  const resize = (d) => sel && set("layout", { ...L, [sel]: { ...L[sel], size: Math.max(0.5, Math.min(sel === "time" ? 100 : 40, +(L[sel].size + d * (STEP[sel] || 1)).toFixed(1))) } });
  if (profile.layout_mode !== "custom") {
    return <button type="button" data-testid="profile-preview-enable-drag" className="tt-btn tt-btn-light tt-btn-sm mt-3" onClick={() => set("layout_mode", "custom")}>{t("enableDrag")}</button>;
  }
  return (
    <div className="flex flex-wrap items-center gap-2 mt-3" data-testid="profile-preview-dragbar">
      <span className="text-sm flex-1 min-w-[12rem]" data-testid="profile-preview-selected">{sel ? <><b>{t(`el_${sel}`)}</b> · {L[sel].x}% / {L[sel].y}% · {t("elSize")} {L[sel].size}</> : <span className="text-[#5A6E85]">{t("dragHint")}</span>}</span>
      <button type="button" data-testid="profile-preview-size-down" disabled={!sel} className="tt-btn tt-btn-light tt-btn-sm !px-3" onClick={() => resize(-1)}>−</button>
      <button type="button" data-testid="profile-preview-size-up" disabled={!sel} className="tt-btn tt-btn-light tt-btn-sm !px-3" onClick={() => resize(1)}>+</button>
      <button type="button" data-testid="profile-preview-reset-selected" disabled={!sel} className="tt-btn tt-btn-light tt-btn-sm" onClick={() => set("layout", { ...L, [sel]: LAYOUT_DEFAULTS[sel] })}>{t("reset")}</button>
      {sel && <button type="button" data-testid="profile-preview-deselect" className="tt-btn tt-btn-light tt-btn-sm" onClick={() => setSel(null)}>✕</button>}
    </div>
  );
};

const nudge = (e, profile, sel, set, rotated) => {
  if (!sel || profile.layout_mode !== "custom") return;
  const L = layoutOf(profile);
  const d = e.shiftKey ? 5 : 0.5;
  // rotated portrait preview: visual right = local up, visual down = local right
  const mv = (rotated ? { ArrowLeft: [0, d], ArrowRight: [0, -d], ArrowUp: [-d, 0], ArrowDown: [d, 0] } : { ArrowLeft: [-d, 0], ArrowRight: [d, 0], ArrowUp: [0, -d], ArrowDown: [0, d] })[e.key];
  if (!mv) return;
  e.preventDefault();
  const el = L[sel];
  set("layout", { ...L, [sel]: { ...el, x: Math.max(0, Math.min(100, el.x + mv[0])), y: Math.max(0, Math.min(100, el.y + mv[1])) } });
};

const Preview = ({ profile, eventName, set }) => {
  const { t } = useI18n();
  const [res, setRes] = useState("1920x1080");
  const [custom, setCustom] = useState("1600x400");
  const [sec, setSec] = useState(45);
  const [run, setRun] = useState(null);
  const [sel, setSel] = useState(null);
  const [videoBg, setVideoBg] = useState(true);
  const edit = profile.layout_mode === "custom" ? {
    selected: sel, onSelect: setSel,
    onMove: (k, x, y) => { const L = layoutOf(profile); set("layout", { ...L, [k]: { ...L[k], x, y } }); },
  } : null;
  useNow(250);
  const ms = run ? Math.max(0, run.ms - (Date.now() - run.at)) : sec * 1000;
  if (run && ms === 0) setTimeout(() => setRun(null), 0);
  const [w, h] = (res === "custom" ? custom : res).split("x").map((n) => parseInt(n, 10) || 1);
  return (
    <div className="tt-card p-4 sticky top-4">
      <div className="flex flex-wrap items-center gap-2 mb-3">
        <div className="tt-eyebrow flex-1">{t("preview")}</div>
        <select data-testid="profile-preview-resolution-select" className="tt-input !min-h-[40px] !w-auto" value={res} onChange={(e) => setRes(e.target.value)}>
          {RESOLUTIONS.map(([a, b]) => <option key={a + "x" + b} value={`${a}x${b}`}>{a}×{b}</option>)}
          <option value="custom">Custom</option>
        </select>
        {res === "custom" && <input className="tt-input !min-h-[40px] !w-32 font-mono" value={custom} onChange={(e) => setCustom(e.target.value)} />}
      </div>
      <div className="bg-[#0B1528]/5 rounded-xl p-3 flex items-center justify-center min-h-[200px]">
        <div style={{ aspectRatio: `${w} / ${h}`, width: w >= h ? "100%" : "auto", height: w >= h ? "auto" : 420, maxHeight: 420, ...(profile.transparent_bg ? (videoBg ? VIDEO_BG : CHECKER) : {}) }}
          className="shadow-2xl outline-none focus-visible:ring-2 focus-visible:ring-[#FF5E1A]" data-testid="profile-preview-frame" tabIndex={0} onKeyDown={(e) => nudge(e, profile, sel, set, profile.orientation === "portrait" && w > h)}>
          <CountdownView profile={profile} ms={ms} status={run ? "running" : "paused"} durationMs={60000} eventName={eventName} edit={edit}
            logoSrc={assetUrl(BACKEND, profile.logo_url) || "/logo.png"} clubLogoSrc={assetUrl(BACKEND, profile.club_logo_url)} testId="profile-preview-clock" />
        </div>
      </div>
      <div className="flex flex-wrap items-center gap-3">
        <DragBar profile={profile} sel={sel} setSel={setSel} set={set} t={t} />
        {profile.transparent_bg && <button type="button" data-testid="profile-preview-bg-toggle" className="tt-btn tt-btn-light tt-btn-sm mt-3" onClick={() => setVideoBg(!videoBg)}>{videoBg ? t("bgChecker") : t("bgVideo")}</button>}
      </div>
      <div className="mt-4">
        <div className="flex items-center gap-2 mb-2">
          <div className="tt-eyebrow flex-1">{t("simulate")}: {Math.ceil(ms / 1000)}s</div>
          <button type="button" data-testid="profile-preview-run-button" className="tt-btn tt-btn-light tt-btn-sm" onClick={() => setRun(run ? null : { ms: Math.max(sec, 1) * 1000, at: Date.now() })}>{run ? t("pause") : t("start")}</button>
        </div>
        <Slider data-testid="profile-preview-simulate-slider" value={[sec]} min={0} max={120} step={1} onValueChange={([v]) => { setRun(null); setSec(v); }} />
      </div>
    </div>
  );
};

const Editor = ({ p, set, setMany }) => {
  const { t } = useI18n();
  const num = (k) => (v) => set(k, Number(v));
  return (
    <div className="space-y-5">
      <Section title={t("general")}>
        <Field label={t("name")}><input data-testid="profile-name-input" className="tt-input" value={p.name} onChange={(e) => set("name", e.target.value)} /></Field>
      </Section>
      <Section title={t("colors")}>
        <div className="grid sm:grid-cols-2 gap-4">
          {!p.transparent_bg && <ColorField testId="profile-bg-color" label={t("bg")} value={p.bg_color} onChange={(v) => set("bg_color", v)} />}
          <ColorField testId="profile-text-color" label={t("text")} value={p.text_color} onChange={(v) => set("text_color", v)} />
          <ColorField testId="profile-warn-color" label={t("warn")} value={p.warn_color} onChange={(v) => set("warn_color", v)} />
          <ColorField testId="profile-end-color" label={t("end")} value={p.end_color} onChange={(v) => set("end_color", v)} />
        </div>
        <ToggleRow testId="profile-transparent-bg-switch" label={t("transparentBg")} checked={p.transparent_bg} onChange={(v) => set("transparent_bg", v)} />
        <ToggleRow testId="profile-text-shadow-switch" label={t("textShadow")} checked={p.text_shadow} onChange={(v) => set("text_shadow", v)} />
        {p.transparent_bg && <StreamHint t={t} />}
      </Section>
      <Section title={t("typography")}>
        <div className="grid sm:grid-cols-2 gap-4">
          <Field label={t("font")}><Select testId="profile-font-select" value={p.font_family} onChange={(v) => set("font_family", v)} options={Object.keys(FONT_STACKS).map((f) => [f, f])} /></Field>
          <Field label={t("weight")}><Select testId="profile-weight-select" value={p.font_weight} onChange={num("font_weight")} options={[[400, "400"], [700, "700"], [900, "900"]]} /></Field>
          <Field label={t("format")}><Select testId="profile-format-select" value={p.format} onChange={(v) => set("format", v)} options={[["mss", "M:SS"], ["mmss", "MM:SS"], ["ss", "SS"], ["auto", "M:SS / SS < 1 min"]]} /></Field>
          <Field label={t("align")}><Select testId="profile-align-select" value={p.align} onChange={(v) => set("align", v)} options={[["left", t("alLeft")], ["center", t("alCenter")], ["right", t("alRight")]]} /></Field>
          <Field label={`${t("size")}: ${p.font_size_pct}`}><Slider value={[p.font_size_pct]} min={30} max={130} step={1} onValueChange={([v]) => set("font_size_pct", v)} /></Field>
          <Field label={`${t("margin")}: ${p.margin_pct}`}><Slider value={[p.margin_pct]} min={0} max={20} step={1} onValueChange={([v]) => set("margin_pct", v)} /></Field>
          <Field label={t("orientation")}><Select testId="profile-orientation-select" value={p.orientation} onChange={(v) => set("orientation", v)} options={[["landscape", t("landscape")], ["portrait", t("portrait")]]} /></Field>
        </div>
      </Section>
      <Section title={t("warnings")}>
        <div className="grid sm:grid-cols-2 gap-4">
          <Field label={t("warnFrom")}><input data-testid="profile-warn-threshold-input" type="number" min={0} className="tt-input" value={p.warn_threshold_s} onChange={(e) => set("warn_threshold_s", Number(e.target.value))} /></Field>
          <Field label={t("endBehavior")}><Select testId="profile-end-behavior-select" value={p.end_behavior} onChange={(v) => set("end_behavior", v)} options={[["hold", t("endHold")], ["text", t("endText")], ["blank", t("endBlank")]]} /></Field>
          {p.end_behavior === "text" && <Field label={t("endText")}><input className="tt-input" value={p.end_text} onChange={(e) => set("end_text", e.target.value)} /></Field>}
        </div>
        <ToggleRow testId="profile-blink-warning-switch" label={t("blinkWarn")} checked={p.blink_warning} onChange={(v) => set("blink_warning", v)} />
        <ToggleRow testId="profile-blink-end-switch" label={t("blinkEnd")} checked={p.blink_end} onChange={(v) => set("blink_end", v)} />
        <ToggleRow testId="profile-yellow-flag-switch" label={t("yellowFlag")} checked={p.yellow_flag} onChange={(v) => set("yellow_flag", v)} />
      </Section>
      <Section title={t("elements")}>
        <ToggleRow testId="profile-show-title-switch" label={t("showTitle")} checked={p.show_title} onChange={(v) => set("show_title", v)} />
        {p.show_title && <input data-testid="profile-title-input" className="tt-input mb-2" value={p.title_text} onChange={(e) => set("title_text", e.target.value)} placeholder={t("title")} />}
        <ToggleRow testId="profile-show-event-switch" label={t("showEvent")} checked={p.show_event} onChange={(v) => set("show_event", v)} />
        <ToggleRow testId="profile-show-progress-switch" label={t("progress")} checked={p.show_progress} onChange={(v) => set("show_progress", v)} />
        <ToggleRow testId="profile-show-logo-switch" label={t("showLogo")} checked={p.show_logo} onChange={(v) => set("show_logo", v)} />
        {p.show_logo && (
          <div className="grid sm:grid-cols-2 gap-4 mt-2">
            <LogoUpload testId="profile-logo-upload" label={t("logo")} value={p.logo_url} onChange={(v) => set("logo_url", v)} />
            <LogoUpload testId="profile-club-logo-upload" label={t("clubLogo")} value={p.club_logo_url} onChange={(v) => set("club_logo_url", v)} />
          </div>
        )}
      </Section>
      <StreamStyles p={p} set={set} setMany={setMany} />
      <LayoutEditor p={p} set={set} />
    </div>
  );
};

export default function Profiles() {
  const { t } = useI18n();
  const { profiles, loadProfiles, settings, loadSettings } = useMaster();
  const [selId, setSelId] = useState(null);
  const [draft, setDraft] = useState(null);

  useEffect(() => {
    if (!profiles.length) return;
    const p = profiles.find((x) => x.id === selId) || profiles[0];
    setSelId(p.id);
    setDraft({ ...p });
  }, [profiles, selId]);

  const set = (k, v) => setDraft((d) => ({ ...d, [k]: v }));
  const setMany = (v) => setDraft((d) => ({ ...d, ...v }));
  const save = async () => {
    try { await api.put(`/profiles/${draft.id}`, draft); await loadProfiles(); toast.success(t("saved")); } catch (e) { toast.error(errMsg(e)); }
  };
  const create = async (base) => {
    const { id, created_at, ...rest } = base || {};
    const { data } = await api.post("/profiles", { ...(base ? rest : {}), name: base ? `${base.name} (2)` : t("newProfile") });
    await loadProfiles();
    setSelId(data.id);
  };
  const remove = async () => {
    if (!window.confirm(t("confirmDelete"))) return;
    try { await api.delete(`/profiles/${draft.id}`); setSelId(null); await loadProfiles(); } catch (e) { toast.error(errMsg(e)); }
  };
  const makeDefault = async () => { await api.put("/settings", { default_profile_id: draft.id }); await loadSettings(); toast.success(t("saved")); };

  return (
    <div className="space-y-5 tt-fade" data-testid="profiles-page">
      <div className="flex flex-wrap items-end gap-3">
        <div className="flex-1"><div className="tt-eyebrow">{t("tabProfiles")}</div><h1 className="tt-h1 text-4xl mt-1">{draft?.name || "…"}</h1></div>
        <button data-testid="profile-new-button" className="tt-btn tt-btn-light tt-btn-sm" onClick={() => create()}><Plus className="w-4 h-4" />{t("newProfile")}</button>
      </div>
      <div className="flex gap-2 overflow-x-auto tt-scroll pb-1">
        {profiles.map((p) => (
          <button key={p.id} data-testid={`profile-tab-${p.id}`} onClick={() => setSelId(p.id)}
            className={`tt-btn tt-btn-light tt-btn-sm whitespace-nowrap ${p.id === selId ? "tt-btn-sel" : ""}`}>
            {p.id === settings?.default_profile_id && <Star className="w-3.5 h-3.5 fill-current" />}{p.name}
          </button>
        ))}
      </div>
      {draft && (
        <div className="grid xl:grid-cols-[minmax(0,1fr)_minmax(0,1.1fr)] gap-6">
          <div className="space-y-4">
            <div className="flex flex-wrap gap-2">
              <button data-testid="profile-save-button" className="tt-btn tt-btn-orange" onClick={save}>{t("save")}</button>
              <button data-testid="profile-duplicate-button" className="tt-btn tt-btn-light" onClick={() => create(draft)}><Copy className="w-4 h-4" />{t("duplicate")}</button>
              <button data-testid="profile-default-button" className="tt-btn tt-btn-light" disabled={draft.id === settings?.default_profile_id} onClick={makeDefault}><Star className="w-4 h-4" />{t("makeDefault")}</button>
              <button data-testid="profile-delete-button" className="tt-btn tt-btn-light" disabled={draft.id === settings?.default_profile_id} onClick={remove}><Trash2 className="w-4 h-4 text-red-600" /></button>
            </div>
            <Editor p={draft} set={set} setMany={setMany} />
          </div>
          <div><Preview profile={draft} eventName={settings?.event_name} set={set} /></div>
        </div>
      )}
    </div>
  );
}
