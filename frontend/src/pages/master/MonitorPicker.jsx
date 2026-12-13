import { useState } from "react";
import { toast } from "sonner";
import { MonitorSmartphone } from "lucide-react";
import { Field, Select } from "../../components/Form";
import { useI18n } from "../../lib/i18n";
import { canPickScreen, listScreens, screenKey } from "../../lib/screens";

// Choose the monitor LIVE opens on (only relevant with 2+ monitors; empty = current monitor)
export const MonitorPicker = ({ value, onChange }) => {
  const { t } = useI18n();
  const [found, setFound] = useState(null);
  const find = async () => {
    try {
      const s = await listScreens();
      setFound(s.map((x) => [screenKey(x), `${screenKey(x)}${x.isPrimary ? " ★" : ""}`]));
      toast.success(`${s.length} ${t("liveScreenFound")}`);
    } catch { toast.error(t("liveScreenDenied")); }
  };
  if (!canPickScreen()) return <p data-testid="live-screen-unsupported" className="text-xs text-[#5A6E85] mt-3">{t("liveScreenNone")}</p>;
  const opts = [["", t("liveScreenCurrent")], ...(found || (value ? [[value, value]] : []))];
  return (
    <Field label={t("liveScreen")} className="mt-3">
      <div className="flex gap-2">
        <div className="flex-1"><Select testId="settings-live-screen-select" value={value || ""} onChange={onChange} options={opts} /></div>
        <button data-testid="settings-live-screen-find-button" type="button" className="tt-btn tt-btn-light tt-btn-sm" onClick={find}>
          <MonitorSmartphone className="w-4 h-4" />{t("liveScreenFind")}
        </button>
      </div>
    </Field>
  );
};
