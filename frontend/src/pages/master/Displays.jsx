import { useState } from "react";
import { toast } from "sonner";
import { Eye, EyeOff, Fingerprint, MonitorOff, Power, RefreshCw, Trash2 } from "lucide-react";
import { Switch } from "../../components/ui/switch";
import { useI18n } from "../../lib/i18n";
import { api, errMsg } from "../../lib/api";
import { useMaster } from "./MasterContext";

const ago = (iso) => {
  if (!iso) return "–";
  const s = Math.round((Date.now() - new Date(iso).getTime()) / 1000);
  return s < 60 ? `${s}s` : s < 3600 ? `${Math.round(s / 60)}m` : new Date(iso).toLocaleString();
};
  const dur = (s) => (s == null ? "–" : s < 3600 ? `${Math.floor(s / 60)}m` : `${Math.floor(s / 3600)}h${Math.floor((s % 3600) / 60)}m`);

const NameCell = ({ d, onSave }) => {
  const [v, setV] = useState(d.name);
  return (
    <input data-testid={`display-name-input-${d.id}`} className="tt-input !min-h-[40px] w-44" value={v} onChange={(e) => setV(e.target.value)}
      onBlur={() => v !== d.name && onSave({ name: v })} onKeyDown={(e) => e.key === "Enter" && e.currentTarget.blur()} />
  );
};

export default function Displays() {
  const { t } = useI18n();
  const { displays, profiles, settings, command, loadDisplays } = useMaster();

  const patch = async (id, body) => {
    try { await api.patch(`/displays/${id}`, body); await loadDisplays(); toast.success(t("saved")); } catch (e) { toast.error(errMsg(e)); }
  };
  const act = async (id, action) => {
    try { await api.post(`/displays/${id}/action`, { action }); toast.success(`${t(action === "restart" ? "restart" : action)} ✓`); } catch (e) { toast.error(errMsg(e)); }
  };
  const remove = async (id) => {
    if (!window.confirm(t("confirmDelete"))) return;
    await api.delete(`/displays/${id}`);
    await loadDisplays();
  };

  const cols = ["name", "id", "status", "profile", "enabled", "blackout", "ip", "hostname", "lastContact", "latency", "syncAcc", "resolution", "orientation", "version", "temperature", "uptime", "connType", "actions"];

  return (
    <div className="space-y-5 tt-fade" data-testid="displays-page">
      <div className="flex flex-wrap items-end gap-3">
        <div className="flex-1 min-w-[200px]">
          <div className="tt-eyebrow">{t("tabDisplays")}</div>
          <h1 className="tt-h1 text-4xl mt-1">{displays.filter((d) => d.online).length} / {displays.length} {t("online")}</h1>
        </div>
        <button data-testid="displays-identify-all-button" className="tt-btn tt-btn-light tt-btn-sm" onClick={() => api.post("/displays/identify-all")}><Fingerprint className="w-4 h-4" /> {t("identifyAll")}</button>
        <button data-testid="displays-blackout-all-button" className="tt-btn tt-btn-navy tt-btn-sm" onClick={() => command("blackout")}><EyeOff className="w-4 h-4" /> {t("blackoutAll")}</button>
        <button data-testid="displays-show-all-button" className="tt-btn tt-btn-orange tt-btn-sm" onClick={() => command("show")}><Eye className="w-4 h-4" /> {t("showAll")}</button>
      </div>
      <div className="tt-rule" />
      {displays.length === 0 ? (
        <div className="tt-card p-12 text-center" data-testid="displays-empty-state">
          <MonitorOff className="w-12 h-12 mx-auto text-[#FF5E1A]" />
          <div className="tt-h1 text-2xl mt-4">{t("noDisplays")}</div>
          <p className="text-[#5A6E85] mt-2">{t("noDisplaysSub")}</p>
        </div>
      ) : (
        <div className="tt-card overflow-x-auto tt-scroll">
          <table className="w-full text-sm" data-testid="displays-table">
            <thead>
              <tr className="text-left">
                {cols.map((c, i) => <th key={c} className={`tt-eyebrow px-3 py-3 whitespace-nowrap border-b border-[#E2E8F0] ${i === 0 ? "sticky left-0 bg-white z-10" : ""}`}>{t(c)}</th>)}
              </tr>
            </thead>
            <tbody>
              {displays.map((d) => (
                <tr key={d.id} className="border-b border-[#E2E8F0] last:border-0 hover:bg-[#F4F6F9]" data-testid={`display-row-${d.id}`}>
                  <td className="px-3 py-2 sticky left-0 bg-white z-10 shadow-[2px_0_0_#E2E8F0]"><NameCell d={d} onSave={(b) => patch(d.id, b)} /></td>
                  <td className="px-3 py-2 font-mono text-xs">{d.id}</td>
                  <td className="px-3 py-2">
                    <span data-testid={`display-status-${d.id}`} className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-bold uppercase ${d.online ? "bg-green-50 text-green-700" : "bg-red-50 text-red-700"}`}>
                      <span className={`w-2 h-2 rounded-full ${d.online ? "bg-green-500" : "bg-red-500"}`} />{d.online ? t("online") : t("offline")}
                    </span>
                  </td>
                  <td className="px-3 py-2">
                    <select data-testid={`display-profile-select-${d.id}`} className="tt-input !min-h-[40px] w-40" value={d.profile_id || ""} onChange={(e) => patch(d.id, { profile_id: e.target.value || null })}>
                      <option value="">{profiles.find((p) => p.id === settings?.default_profile_id)?.name} ({t("default")})</option>
                      {profiles.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
                    </select>
                  </td>
                  <td className="px-3 py-2"><Switch data-testid={`display-enabled-switch-${d.id}`} checked={d.enabled !== false} onCheckedChange={(v) => patch(d.id, { enabled: v })} /></td>
                  <td className="px-3 py-2"><Switch data-testid={`display-blackout-switch-${d.id}`} checked={!!d.blackout} onCheckedChange={(v) => patch(d.id, { blackout: v })} /></td>
                  <td className="px-3 py-2 font-mono text-xs">{d.ip || "–"}</td>
                  <td className="px-3 py-2 text-xs">{d.hostname || "–"}</td>
                  <td className="px-3 py-2 text-xs whitespace-nowrap">{ago(d.last_contact || d.last_seen)}</td>
                  <td className="px-3 py-2 tabular-nums text-xs">{d.online && d.latency_ms != null ? `${d.latency_ms} ms` : "–"}</td>
                  <td className="px-3 py-2 tabular-nums text-xs" data-testid={`display-sync-${d.id}`}>{d.online && d.sync_accuracy_ms != null ? `±${d.sync_accuracy_ms} ms` : "–"}</td>
                  <td className="px-3 py-2 text-xs">{d.resolution || "–"}</td>
                  <td className="px-3 py-2 text-xs">{d.orientation ? t(d.orientation) : "–"}</td>
                  <td className="px-3 py-2 text-xs">{d.version || "–"}</td>
                  <td className="px-3 py-2 text-xs">{d.temperature != null ? `${d.temperature}°C` : t("na")}</td>
                  <td className="px-3 py-2 text-xs">{d.online ? dur(d.uptime_s) : "–"}</td>
                  <td className="px-3 py-2 text-xs">{d.connection_type || "–"}</td>
                  <td className="px-3 py-2">
                    <div className="flex gap-1">
                      <button title={t("identify")} data-testid={`display-identify-button-${d.id}`} disabled={!d.online} onClick={() => act(d.id, "identify")} className="tt-btn tt-btn-light tt-btn-sm !px-2.5"><Fingerprint className="w-4 h-4" /></button>
                      <button title={t("refresh")} data-testid={`display-refresh-button-${d.id}`} disabled={!d.online} onClick={() => act(d.id, "refresh")} className="tt-btn tt-btn-light tt-btn-sm !px-2.5"><RefreshCw className="w-4 h-4" /></button>
                      <button title={t("restart")} data-testid={`display-restart-button-${d.id}`} disabled={!d.online} onClick={() => act(d.id, "restart")} className="tt-btn tt-btn-light tt-btn-sm !px-2.5"><Power className="w-4 h-4" /></button>
                      <button title={t("remove")} data-testid={`display-delete-button-${d.id}`} onClick={() => remove(d.id)} className="tt-btn tt-btn-light tt-btn-sm !px-2.5 hover:!border-red-500"><Trash2 className="w-4 h-4 text-red-600" /></button>
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
