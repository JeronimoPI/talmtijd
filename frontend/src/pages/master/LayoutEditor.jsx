import { RotateCcw } from "lucide-react";
import { Slider } from "../../components/ui/slider";
import { Field, Section, Select } from "../../components/Form";
import { useI18n } from "../../lib/i18n";
import { ELEMENTS, LAYOUT_DEFAULTS, layoutOf } from "../../lib/layout";

const VISIBLE = { time: () => true, title: (p) => p.show_title, event: (p) => p.show_event, logo: (p) => p.show_logo, club_logo: (p) => p.show_logo, progress: (p) => p.show_progress };

const Knob = ({ label, value, min, max, step = 1, onChange, tid }) => (
  <Field label={`${label}: ${value}%`}>
    <Slider data-testid={tid} value={[value]} min={min} max={max} step={step} onValueChange={([v]) => onChange(v)} />
  </Field>
);

const ElementRow = ({ k, el, onChange, visible, t }) => (
  <div className={`rounded-xl border-2 border-[#E2E8F0] p-3 ${visible ? "" : "opacity-50"}`} data-testid={`layout-element-${k}`}>
    <div className="flex items-center gap-2 mb-2">
      <span className="font-bold text-sm flex-1">{t(`el_${k}`)}</span>
      {!visible && <span className="text-xs text-[#5A6E85]">{t("elHidden")}</span>}
      <button type="button" data-testid={`layout-reset-${k}`} title={t("reset")} className="tt-btn tt-btn-light tt-btn-sm !px-2" onClick={() => onChange(LAYOUT_DEFAULTS[k])}><RotateCcw className="w-3.5 h-3.5" /></button>
    </div>
    <div className={`grid gap-4 ${k === "progress" ? "sm:grid-cols-4" : "sm:grid-cols-3"}`}>
      <Knob tid={`layout-${k}-x`} label={t("posX")} value={el.x} min={0} max={100} onChange={(v) => onChange({ ...el, x: v })} />
      <Knob tid={`layout-${k}-y`} label={t("posY")} value={el.y} min={0} max={100} onChange={(v) => onChange({ ...el, y: v })} />
      <Knob tid={`layout-${k}-size`} label={t("elSize")} value={el.size} min={k === "progress" ? 0.5 : 1} max={k === "time" ? 100 : 40} step={0.5} onChange={(v) => onChange({ ...el, size: v })} />
      {k === "progress" && <Knob tid="layout-progress-width" label={t("elWidth")} value={el.width} min={10} max={100} onChange={(v) => onChange({ ...el, width: v })} />}
    </div>
  </div>
);

export const LayoutEditor = ({ p, set }) => {
  const { t } = useI18n();
  const L = layoutOf(p);
  const custom = p.layout_mode === "custom";
  return (
    <Section title={t("layoutTitle")}>
      <Field label={t("layoutMode")}>
        <Select testId="profile-layout-mode-select" value={custom ? "custom" : "auto"} onChange={(v) => set("layout_mode", v)} options={[["auto", t("layoutAuto")], ["custom", t("layoutCustom")]]} />
      </Field>
      <p className="text-xs text-[#5A6E85] mt-2">{t(custom ? "layoutCustomHint" : "layoutAutoHint")}</p>
      {custom && (
        <div className="space-y-3 mt-4">
          {ELEMENTS.map((k) => <ElementRow key={k} k={k} el={L[k]} visible={VISIBLE[k](p)} t={t} onChange={(v) => set("layout", { ...L, [k]: v })} />)}
          <button type="button" data-testid="layout-reset-all" className="tt-btn tt-btn-light tt-btn-sm" onClick={() => set("layout", LAYOUT_DEFAULTS)}><RotateCcw className="w-4 h-4" />{t("layoutResetAll")}</button>
        </div>
      )}
    </Section>
  );
};
