import { useEffect, useRef, useState } from "react";
import { toast } from "sonner";
import { Download, Minus, Pause, Play, Plus, RotateCcw, RotateCw, Square, SquareSlash, Trash2, Upload, Usb } from "lucide-react";
import { Slider } from "../../components/ui/slider";
import { ColorField, Field, Section, Select } from "../../components/Form";
import { useI18n } from "../../lib/i18n";
import { api, errMsg } from "../../lib/api";
import { useMaster } from "./MasterContext";
import { DeckConnections } from "./DeckConnections";

const MODELS = { mini: { name: "Mini", cols: 3, keys: 6 }, mk2: { name: "MK.2", cols: 5, keys: 15 }, xl: { name: "XL", cols: 8, keys: 32 } };
const ICONS = { play: Play, pause: Pause, stop: Square, reset: RotateCcw, restart: RotateCw, plus: Plus, minus: Minus, blackout: SquareSlash };
const ACTIONS = ["none", "toggle", "start", "pause", "resume", "stop", "reset", "restart", "select", "adjust", "blackout", "show", "blackout_toggle", "timer_display", "status_displays", "group_blackout_toggle", "group_blackout", "group_show", "live_toggle", "live_enter", "live_exit", "page_next", "page_prev", "page_goto"];
const GROUP_ACTIONS = ["group_blackout_toggle", "group_blackout", "group_show"];
const NEEDS_VALUE = ["select", "adjust", "page_goto"];
const blankKey = () => ({ action: "none", value: null, label: "", icon: "", bg: "#0B1528", fg: "#FFFFFF", long_action: "none", long_value: null });

const KeyFace = ({ k, selected, onClick, idx }) => {
  const { displays } = useMaster();
  const Icon = ICONS[k.icon];
  const dyn = k.action === "timer_display" ? "1:00" : k.action === "status_displays" ? `${displays.filter((d) => d.online).length}/${displays.length}` : "";
  return (
    <button data-testid={`deck-key-${idx}`} onClick={onClick}
      className={`aspect-square rounded-xl flex flex-col items-center justify-center gap-1 p-1 text-[11px] font-black uppercase transition-transform duration-150 hover:scale-[1.04] ${selected ? "ring-4 ring-[#FF5E1A] ring-offset-2 ring-offset-[#0B1528]" : ""}`}
      style={{ background: k.action === "none" ? "#1E293B" : k.bg, color: k.fg }}>
      {Icon && <Icon className="w-1/3 h-1/3" strokeWidth={3} />}
      <span className="leading-tight text-center break-all tt-display">{k.label || dyn}</span>
    </button>
  );
};

const GroupValue = ({ k, field, onChange, t }) => {
  const [groups, setGroups] = useState([]);
  useEffect(() => { api.get("/registry/groups").then((r) => setGroups(r.data)).catch(() => {}); }, []);
  const pick = (gid) => {
    const g = groups.find((x) => x.id === gid);
    onChange({ ...k, [field]: gid || null, ...(field === "value" && g && !k.label ? { label: g.name.slice(0, 10).toUpperCase(), icon: k.icon || "blackout" } : {}) });
  };
  return (
    <Field label={t("group")}>
      <select data-testid={`deck-key-${field === "value" ? "" : "long-"}group-select`} className="tt-input" value={k[field] || ""} onChange={(e) => pick(e.target.value)}>
        <option value="">{t("chooseGroup")}</option>{groups.map((g) => <option key={g.id} value={g.id}>{g.name}</option>)}
      </select>
    </Field>
  );
};

const KeyEditor = ({ k, onChange }) => {
  const { t } = useI18n();
  const set = (f, v) => onChange({ ...k, [f]: v, ...(f === "action" && GROUP_ACTIONS.includes(v) !== GROUP_ACTIONS.includes(k.action) ? { value: null } : {}) });
  const actOpts = ACTIONS.map((a) => [a, t(`act_${a}`)]);
  return (
    <div className="space-y-4" data-testid="deck-key-editor">
      <div className="grid sm:grid-cols-2 gap-4">
        <Field label={t("action")}><Select testId="deck-key-action-select" value={k.action} onChange={(v) => set("action", v)} options={actOpts} /></Field>
        {NEEDS_VALUE.includes(k.action) && <Field label={`${t("value")} (s / #)`}><input data-testid="deck-key-value-input" type="number" className="tt-input" value={k.value ?? ""} onChange={(e) => set("value", e.target.value === "" ? null : Number(e.target.value))} /></Field>}
        {GROUP_ACTIONS.includes(k.action) && <GroupValue k={k} field="value" onChange={onChange} t={t} />}
        <Field label={t("label")}><input data-testid="deck-key-label-input" className="tt-input" value={k.label} maxLength={10} onChange={(e) => set("label", e.target.value)} /></Field>
        <Field label={t("icon")}><Select testId="deck-key-icon-select" value={k.icon || ""} onChange={(v) => set("icon", v)} options={[["", "–"], ...Object.keys(ICONS).map((i) => [i, i])]} /></Field>
        <ColorField testId="deck-key-bg-color" label={t("bgColor")} value={k.bg} onChange={(v) => set("bg", v)} />
        <ColorField testId="deck-key-fg-color" label={t("fgColor")} value={k.fg} onChange={(v) => set("fg", v)} />
        <Field label={t("longAction")}><Select testId="deck-key-long-action-select" value={k.long_action || "none"} onChange={(v) => set("long_action", v)} options={actOpts} /></Field>
        {GROUP_ACTIONS.includes(k.long_action) && <GroupValue k={k} field="long_value" onChange={onChange} t={t} />}
        {NEEDS_VALUE.includes(k.long_action) && <Field label={`${t("value")} (${t("longPress")})`}><input type="number" className="tt-input" value={k.long_value ?? ""} onChange={(e) => set("long_value", e.target.value === "" ? null : Number(e.target.value))} /></Field>}
      </div>
      <button className="tt-btn tt-btn-light tt-btn-sm" onClick={() => onChange(blankKey())}><Trash2 className="w-4 h-4" /> {t("clear")}</button>
    </div>
  );
};

export default function StreamDeck() {
  const { t } = useI18n();
  const { deck } = useMaster();
  const [layouts, setLayouts] = useState(null);
  const [model, setModel] = useState("mk2");
  const [page, setPage] = useState(0);
  const [sel, setSel] = useState(null);
  const fileRef = useRef();

  useEffect(() => { api.get("/streamdeck/layouts").then((r) => setLayouts(r.data.layouts)); }, []);
  if (!layouts) return null;
  const lay = layouts[model];
  const pg = lay.pages[Math.min(page, lay.pages.length - 1)];
  const keys = Array.from({ length: MODELS[model].keys }, (_, i) => pg.keys[i] || blankKey());

  const update = (fn) => setLayouts((L) => { const c = structuredClone(L); fn(c[model]); return c; });
  const setKey = (idx, k) => update((l) => { const p = l.pages[page]; p.keys = Array.from({ length: MODELS[model].keys }, (_, i) => p.keys[i] || blankKey()); p.keys[idx] = k; });
  const save = async (L = layouts) => { try { setLayouts((await api.put("/streamdeck/layouts", { layouts: L })).data.layouts); toast.success(t("saved")); } catch (e) { toast.error(errMsg(e)); } };
  const exportJson = () => {
    const a = document.createElement("a");
    a.href = URL.createObjectURL(new Blob([JSON.stringify({ app: "talmtijd-streamdeck", layouts }, null, 2)], { type: "application/json" }));
    a.download = "talmtijd-streamdeck.json";
    a.click();
  };
  const importJson = async (file) => {
    try { const d = JSON.parse(await file.text()); await save(d.layouts || d); } catch (e) { toast.error(errMsg(e)); }
  };
  const resetDefault = async () => { if (window.confirm(t("resetDefault") + "?")) setLayouts((await api.post("/streamdeck/layouts/reset")).data.layouts); };

  return (
    <div className="space-y-5 tt-fade" data-testid="streamdeck-page">
      <DeckConnections />
      <div className="flex flex-wrap items-end gap-3">
        <div className="flex-1"><div className="tt-eyebrow">{t("tabDeck")}</div><h1 className="tt-h1 text-4xl mt-1">Stream Deck {MODELS[model].name}</h1></div>
        <button data-testid="deck-export-button" className="tt-btn tt-btn-light tt-btn-sm" onClick={exportJson}><Download className="w-4 h-4" />{t("export")}</button>
        <button data-testid="deck-import-button" className="tt-btn tt-btn-light tt-btn-sm" onClick={() => fileRef.current.click()}><Upload className="w-4 h-4" />{t("import")}</button>
        <input ref={fileRef} type="file" accept="application/json" className="hidden" onChange={(e) => e.target.files[0] && importJson(e.target.files[0])} />
        <button data-testid="deck-reset-button" className="tt-btn tt-btn-light tt-btn-sm" onClick={resetDefault}><RotateCcw className="w-4 h-4" />{t("resetDefault")}</button>
        <button data-testid="deck-save-button" className="tt-btn tt-btn-orange tt-btn-sm" onClick={() => save()}>{t("save")}</button>
      </div>
      <div className="tt-card p-4 flex items-start gap-3" data-testid="deck-status-card">
        <Usb className={`w-6 h-6 mt-0.5 ${deck?.devices?.length ? "text-green-600" : "text-[#5A6E85]"}`} />
        <div className="text-sm">
          <div className="font-bold">{deck?.devices?.length ? deck.devices.map((d) => `${d.deck_type} · ${d.serial} · ${t("page")} ${d.page + 1}`).join(" | ") : t("deckNone")}</div>
          <div className="text-[#5A6E85] mt-1">{t("deckNote")}</div>
        </div>
      </div>
      <div className="flex flex-wrap gap-2">
        {Object.entries(MODELS).map(([m, info]) => (
          <button key={m} data-testid={`deck-model-${m}-button`} onClick={() => { setModel(m); setPage(0); setSel(null); }} className={`tt-btn tt-btn-light tt-btn-sm ${m === model ? "tt-btn-sel" : ""}`}>{info.name} ({info.keys})</button>
        ))}
        <div className="w-px bg-[#E2E8F0] mx-2" />
        {lay.pages.map((p, i) => (
          <button key={i} data-testid={`deck-page-${i}-button`} onClick={() => { setPage(i); setSel(null); }} className={`tt-btn tt-btn-light tt-btn-sm ${i === page ? "tt-btn-sel" : ""}`}>{i + 1}. {p.name || t("page")}</button>
        ))}
        <button data-testid="deck-add-page-button" className="tt-btn tt-btn-light tt-btn-sm" onClick={() => { update((l) => l.pages.push({ name: `${t("page")} ${l.pages.length + 1}`, keys: [] })); setPage(lay.pages.length); }}><Plus className="w-4 h-4" /></button>
        {lay.pages.length > 1 && <button data-testid="deck-remove-page-button" className="tt-btn tt-btn-light tt-btn-sm" onClick={() => { update((l) => l.pages.splice(page, 1)); setPage(0); setSel(null); }}><Trash2 className="w-4 h-4" /></button>}
      </div>
      <div className="grid xl:grid-cols-[minmax(0,1.2fr)_minmax(0,1fr)] gap-6">
        <div className="bg-[#0B1528] rounded-3xl p-6 shadow-2xl">
          <input className="bg-transparent text-white tt-eyebrow !text-white/60 mb-4 outline-none" value={pg.name || ""} onChange={(e) => update((l) => { l.pages[page].name = e.target.value; })} data-testid="deck-page-name-input" />
          <div className="grid gap-3" style={{ gridTemplateColumns: `repeat(${MODELS[model].cols}, minmax(0, 1fr))` }}>
            {keys.map((k, i) => <KeyFace key={i} idx={i} k={k} selected={sel === i} onClick={() => setSel(i)} />)}
          </div>
        </div>
        <div className="space-y-5">
          <Section title={sel === null ? t("selectKey") : `#${sel + 1}`}>
            {sel !== null ? <KeyEditor k={keys[sel]} onChange={(k) => setKey(sel, k)} /> : <p className="text-sm text-[#5A6E85]">{t("selectKey")}</p>}
          </Section>
          <Section title={t("general")}>
            <Field label={`${t("brightness")}: ${lay.brightness}%`}><Slider data-testid="deck-brightness-slider" value={[lay.brightness]} min={5} max={100} step={5} onValueChange={([v]) => update((l) => { l.brightness = v; })} /></Field>
            <Field label={t("longMs")} className="mt-4"><input type="number" className="tt-input" value={lay.long_press_ms} onChange={(e) => update((l) => { l.long_press_ms = Number(e.target.value); })} /></Field>
          </Section>
        </div>
      </div>
    </div>
  );
}
