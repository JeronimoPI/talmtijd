import { useCallback, useEffect, useState } from "react";
import { toast } from "sonner";
import { Eye, EyeOff, Layers } from "lucide-react";
import { useI18n } from "../../lib/i18n";
import { api, errMsg } from "../../lib/api";

// One-tap blackout/show per display group; available to admin and operator
export const GroupQuickBlackout = () => {
  const { t } = useI18n();
  const [groups, setGroups] = useState([]);
  const [busy, setBusy] = useState("");
  const load = useCallback(() => api.get("/registry/groups").then((r) => setGroups(r.data)).catch(() => {}), []);
  useEffect(() => { load(); const iv = setInterval(load, 3000); return () => clearInterval(iv); }, [load]);
  const toggle = async (g) => {
    setBusy(g.id);
    try { await api.post(`/registry/groups/${g.id}/action`, { action: g.blackout ? "show" : "blackout" }); } catch (e) { toast.error(errMsg(e)); }
    setBusy("");
    load();
  };
  if (!groups.length) return null;
  return (
    <div data-testid="control-groups">
      <div className="tt-eyebrow mb-2 flex items-center gap-1.5"><Layers className="w-3.5 h-3.5" />{t("groups")}</div>
      <div className="space-y-2">
        {groups.map((g) => (
          <button key={g.id} data-testid={`control-group-toggle-${g.id}`} disabled={!g.count || busy === g.id} onClick={() => toggle(g)}
            className={`tt-btn tt-btn-sm w-full !justify-between ${g.blackout ? "tt-btn-orange" : "tt-btn-navy"}`}>
            <span className="flex items-center gap-2 truncate">{g.blackout ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}{g.name}</span>
            <span className="text-xs opacity-80 whitespace-nowrap">{g.blackout ? t("blackedOut") : `${g.online}/${g.count}`}</span>
          </button>
        ))}
      </div>
      <p className="text-xs text-[#5A6E85] mt-2">{t("groupTapHint")}</p>
    </div>
  );
};
