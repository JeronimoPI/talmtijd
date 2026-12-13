import { useState } from "react";
import { toast } from "sonner";
import { Tv } from "lucide-react";
import { Field, Section, Select, ToggleRow } from "../../components/Form";
import { useI18n } from "../../lib/i18n";
import { ROLE_KEY, api, errMsg } from "../../lib/api";
import { useMaster } from "./MasterContext";
import { MonitorPicker } from "./MonitorPicker";

// Settings for the Master's own screen in LIVE mode (no display registration involved)
export const LocalDisplay = () => {
  const { t } = useI18n();
  const { settings, setSettings, profiles, setLive } = useMaster();
  const [f, setF] = useState(null);
  const v = f || settings || {};
  const set = (k, val) => setF({ ...v, [k]: val });
  const save = async () => {
    try {
      const { local_profile_id, live_touch_exit, live_autostart, live_exit_key, live_hide_cursor, live_screen, live_corner } = v;
      setSettings((await api.put("/settings", { local_profile_id, live_touch_exit, live_autostart, live_exit_key, live_hide_cursor, live_screen: live_screen || "", live_corner: live_corner || "off" })).data);
      setF(null);
      toast.success(t("saved"));
    } catch (e) { toast.error(errMsg(e)); }
  };
  const resetStartup = () => { localStorage.removeItem("tt_remember_role"); localStorage.removeItem(ROLE_KEY); toast.success(t("startupReset")); };
  return (
    <Section title={t("localDisplay")}>
      <p className="text-xs text-[#5A6E85] mb-3">{t("localDisplayHint")}</p>
      <Field label={t("localProfile")}>
        <Select testId="settings-local-profile-select" value={v.local_profile_id || "local"} onChange={(x) => set("local_profile_id", x)} options={profiles.map((p) => [p.id, p.name])} />
      </Field>
      <MonitorPicker value={v.live_screen} onChange={(x) => set("live_screen", x)} />
      <Field label={t("liveCorner")} className="mt-3">
        <Select testId="settings-live-corner-select" value={v.live_corner || "off"} onChange={(x) => set("live_corner", x)}
          options={[["off", t("cornerOff")], ["top-left", t("cornerTL")], ["top-right", t("cornerTR")], ["bottom-left", t("cornerBL")], ["bottom-right", t("cornerBR")]]} />
      </Field>
      <Field label={t("liveExitKey")} className="mt-3">
        <input data-testid="settings-live-exit-key-input" className="tt-input" maxLength={20} placeholder="F10" value={v.live_exit_key || ""} onChange={(e) => set("live_exit_key", e.target.value)} />
      </Field>
      <ToggleRow testId="settings-live-touch-exit-switch" label={t("liveTouchExit")} checked={v.live_touch_exit !== false} onChange={(x) => set("live_touch_exit", x)} />
      <ToggleRow testId="settings-live-hide-cursor-switch" label={t("liveHideCursor")} checked={v.live_hide_cursor !== false} onChange={(x) => set("live_hide_cursor", x)} />
      <ToggleRow testId="settings-live-autostart-switch" label={t("liveAutostart")} checked={!!v.live_autostart} onChange={(x) => set("live_autostart", x)} />
      <div className="flex flex-wrap gap-2 mt-4">
        <button data-testid="settings-local-save-button" className="tt-btn tt-btn-orange tt-btn-sm" onClick={save}>{t("save")}</button>
        <button data-testid="settings-live-test-button" className="tt-btn tt-btn-navy tt-btn-sm" onClick={() => setLive(true)}><Tv className="w-4 h-4" />LIVE</button>
        <button data-testid="settings-startup-reset-button" className="tt-btn tt-btn-light tt-btn-sm" onClick={resetStartup}>{t("startupChoice")}</button>
      </div>
    </Section>
  );
};
