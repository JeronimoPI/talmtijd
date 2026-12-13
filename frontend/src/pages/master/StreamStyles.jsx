import { Check } from "lucide-react";
import { Slider } from "../../components/ui/slider";
import { ColorField, Field, Section, ToggleRow } from "../../components/Form";
import { boxStyle } from "../../components/CountdownView";
import { FONT_STACKS } from "../../lib/time";
import { useI18n } from "../../lib/i18n";

const BASE = { transparent_bg: true, box_border: "" };
export const STREAM_THEMES = [
  { id: "glass", v: { ...BASE, box_enabled: true, box_color: "#0B1528", box_opacity: 72, box_radius: 14, box_text_too: true, text_shadow: false, text_color: "#FFFFFF", warn_color: "#FFD000", end_color: "#FF4D4D" } },
  { id: "orange", v: { ...BASE, box_enabled: true, box_color: "#FF5E1A", box_opacity: 100, box_radius: 10, box_text_too: true, text_shadow: false, text_color: "#FFFFFF", warn_color: "#0B1528", end_color: "#0B1528" } },
  { id: "white", v: { ...BASE, box_enabled: true, box_color: "#FFFFFF", box_opacity: 94, box_radius: 12, box_text_too: true, text_shadow: false, text_color: "#0B1528", warn_color: "#D97706", end_color: "#DC2626" } },
  { id: "scoreboard", v: { ...BASE, box_enabled: true, box_color: "#000000", box_opacity: 100, box_radius: 0, box_text_too: true, box_border: "#FF5E1A", text_shadow: false, text_color: "#FFD000", warn_color: "#FF8A00", end_color: "#FF2A2A" } },
  { id: "minimal", v: { ...BASE, box_enabled: false, text_shadow: true, text_color: "#FFFFFF", warn_color: "#FFD000", end_color: "#FF2A2A" } },
];

const SAMPLE = { backgroundImage: "url(/stream-sample.jpg)", backgroundSize: "cover", backgroundPosition: "center" };
const matches = (p, v) => Object.entries(v).every(([k, x]) => (p[k] ?? "") === x);

const ThemeCard = ({ th, p, onPick, t }) => {
  const s = { ...p, ...th.v };
  const on = matches(p, th.v);
  return (
    <button type="button" data-testid={`stream-theme-${th.id}`} onClick={() => onPick(th.v)}
      className={`relative flex flex-col justify-start rounded-xl border-2 p-3 text-left transition-colors ${on ? "border-[#FF5E1A]" : "border-[#E2E8F0] hover:border-[#0B1528]/30"}`}>
      <div className="h-16 rounded-lg flex items-center justify-center bg-[#5B6B7F]" style={SAMPLE}>
        <span style={{ fontFamily: FONT_STACKS[s.font_family] || FONT_STACKS.Chivo, fontWeight: s.font_weight, fontSize: 26, lineHeight: 1, color: s.text_color, textShadow: s.text_shadow ? "0 1px 3px rgba(0,0,0,.9)" : undefined, ...boxStyle(s) }}>0:42</span>
      </div>
      <div className="font-bold text-sm mt-2 flex items-center gap-1">{on && <Check className="w-4 h-4 text-[#FF5E1A]" />}{t(`st_${th.id}`)}</div>
    </button>
  );
};

export const StreamStyles = ({ p, set, setMany }) => {
  const { t } = useI18n();
  return (
    <Section title={t("streamStyles")}>
      <p className="text-xs text-[#5A6E85] mb-3">{t("streamStylesHint")}</p>
      <div className="grid grid-cols-2 sm:grid-cols-3 xl:grid-cols-5 gap-3" data-testid="stream-themes">
        {STREAM_THEMES.map((th) => <ThemeCard key={th.id} th={th} p={p} t={t} onPick={setMany} />)}
      </div>
      <ToggleRow testId="profile-box-switch" label={t("boxEnabled")} checked={!!p.box_enabled} onChange={(v) => set("box_enabled", v)} />
      {p.box_enabled && (
        <div className="grid sm:grid-cols-3 gap-4 mt-2" data-testid="profile-box-settings">
          <ColorField testId="profile-box-color" label={t("boxColor")} value={p.box_color || "#0B1528"} onChange={(v) => set("box_color", v)} />
          <Field label={`${t("boxOpacity")}: ${p.box_opacity ?? 80}%`}><Slider data-testid="profile-box-opacity" value={[p.box_opacity ?? 80]} min={10} max={100} step={1} onValueChange={([v]) => set("box_opacity", v)} /></Field>
          <Field label={`${t("boxRadius")}: ${p.box_radius ?? 12}`}><Slider data-testid="profile-box-radius" value={[p.box_radius ?? 12]} min={0} max={50} step={1} onValueChange={([v]) => set("box_radius", v)} /></Field>
          <div className="sm:col-span-3"><ToggleRow testId="profile-box-text-switch" label={t("boxTextToo")} checked={!!p.box_text_too} onChange={(v) => set("box_text_too", v)} /></div>
        </div>
      )}
    </Section>
  );
};
