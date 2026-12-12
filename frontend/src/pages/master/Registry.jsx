import { useCallback, useEffect, useMemo, useState } from "react";
import { toast } from "sonner";
import { AppWindow, Ban, Check, Eye, EyeOff, Fingerprint, MonitorOff, Power, Radar, RefreshCw, Search, Server, ShieldCheck, Trash2, Unlink, X } from "lucide-react";
import { useI18n } from "../../lib/i18n";
import { api, errMsg } from "../../lib/api";
import { useMaster } from "./MasterContext";
import { GroupsPanel } from "./GroupsPanel";

const FILTERS = ["all", "new", "pending", "approved", "available", "assigned", "online", "offline", "blocked"];
const STATUS_TONE = { pending: "bg-[#FFD000]/30 text-[#7A5B00]", approved: "bg-green-50 text-green-700", rejected: "bg-red-50 text-red-700", blocked: "bg-red-600 text-white" };
const ago = (iso) => { if (!iso) return "–"; const s = Math.round((Date.now() - new Date(iso).getTime()) / 1000); return s < 60 ? `${s}s` : s < 3600 ? `${Math.round(s / 60)}m` : new Date(iso).toLocaleString(); };
const match = (d, f) => ({
  all: true, new: d.status === "pending" && Date.now() - new Date(d.created_at).getTime() < 600000, pending: d.status === "pending",
  approved: d.status === "approved", available: d.status === "approved" && !d.master_id && d.online, assigned: !!d.master_id,
  online: d.online, offline: !d.online, blocked: d.status === "blocked",
}[f]);

const Btn = ({ tid, title, onClick, disabled, children, tone = "" }) => (
  <button data-testid={tid} title={title} disabled={disabled} onClick={onClick} className={`tt-btn tt-btn-light tt-btn-sm !px-2.5 ${tone}`}>{children}</button>
);

const NameCell = ({ d, onSave }) => {
  const [v, setV] = useState(d.name);
  useEffect(() => setV(d.name), [d.name]);
  return <input data-testid={`screen-name-input-${d.id}`} className="tt-input !min-h-[38px] w-40 min-w-[10rem]" value={v} onChange={(e) => setV(e.target.value)} onBlur={() => v.trim() && v !== d.name && onSave({ name: v.trim() })} onKeyDown={(e) => e.key === "Enter" && e.currentTarget.blur()} />;
};

const MastersPanel = ({ masters, reload, settings }) => {
  const { t } = useI18n();
  const patch = async (id, body) => { try { await api.patch(`/registry/masters/${id}`, body); reload(); } catch (e) { toast.error(errMsg(e)); } };
  const remove = async (id) => { if (window.confirm(t("confirmDelete"))) { await api.delete(`/registry/masters/${id}`).catch((e) => toast.error(errMsg(e))); reload(); } };
  return (
    <div className="tt-card p-5" data-testid="masters-panel">
      <div className="flex items-center gap-2 mb-3"><Server className="w-5 h-5 text-[#FF5E1A]" /><span className="tt-h1 text-base flex-1">{t("mastersTitle")}</span></div>
      <div className="space-y-2">
        {masters.map((m) => (
          <div key={m.id} className="rounded-xl border-2 border-[#E2E8F0] p-3" data-testid={`master-row-${m.id}`}>
            <div className="flex items-center gap-2">
              <span className={`w-2.5 h-2.5 rounded-full ${m.online ? "bg-green-500" : "bg-red-500"}`} />
              <div className="flex-1 min-w-0"><input className="tt-input !min-h-[36px] font-bold" defaultValue={m.name} onBlur={(e) => e.target.value !== m.name && patch(m.id, { name: e.target.value })} data-testid={`master-name-input-${m.id}`} /></div>
              <div className="w-32 shrink-0"><input className="tt-input !min-h-[36px]" defaultValue={m.discipline} placeholder={t("eventName")} onBlur={(e) => e.target.value !== m.discipline && patch(m.id, { discipline: e.target.value })} /></div>
            </div>
            <div className="flex flex-wrap items-center gap-x-3 gap-y-1 mt-2 text-xs text-[#5A6E85]">
              <span className="font-mono">{m.id}</span>
              {m.local && <span className="font-bold text-[#0B1528]">{t("thisMaster")}</span>}
              <span>{m.ip || m.address || "–"}</span><span>v{m.version || "?"}</span>
              <span>{m.timer_status ? t(`st_${m.timer_status}`) : t("offline")}</span>
              <span>{m.screens_online}/{m.screens_assigned} {t("tabDisplays").toLowerCase()}</span>
              {m.rtt_ms != null && <span>RTT {m.rtt_ms} ms</span>}
              {m.blocked && <span className="text-red-600 font-bold">{t("blocked")}</span>}
              {!m.local && (
                <span className="ml-auto flex gap-1">
                  <Btn tid={`master-block-${m.id}`} title={m.blocked ? t("unblock") : t("block")} onClick={() => patch(m.id, { blocked: !m.blocked })}><Ban className="w-4 h-4" /></Btn>
                  <Btn tid={`master-remove-${m.id}`} title={t("remove")} onClick={() => remove(m.id)}><Trash2 className="w-4 h-4 text-red-600" /></Btn>
                </span>
              )}
            </div>
          </div>
        ))}
      </div>
      <div className="mt-4 rounded-xl bg-[#F4F6F9] p-3 text-xs" data-testid="master-join-info">
        <div className="font-bold mb-1">{t("joinTitle")}</div>
        <div className="text-[#5A6E85]">{t("joinHint")}</div>
        <pre className="mt-2 bg-[#0B1528] text-white/90 rounded-lg p-2 overflow-x-auto tt-scroll">{`REGISTRY_URL=${window.location.origin}\nREGISTRY_JOIN_KEY=${settings?.master_join_key || "…"}`}</pre>
      </div>
    </div>
  );
};

export default function Registry() {
  const { t } = useI18n();
  const { displays: screens, loadDisplays, profiles, settings } = useMaster();
  const [masters, setMasters] = useState([]);
  const [filter, setFilter] = useState("all");
  const [q, setQ] = useState("");
  const [sel, setSel] = useState([]);
  const [bulkMaster, setBulkMaster] = useState("");
  const [bulkGroup, setBulkGroup] = useState("");
  const [groups, setGroups] = useState([]);

  const loadGroups = useCallback(async () => setGroups((await api.get("/registry/groups")).data), []);
  const loadMasters = useCallback(async () => { setMasters((await api.get("/registry/masters")).data); await loadGroups(); }, [loadGroups]);
  const findDisplays = useCallback(async () => { await api.get("/registry/screens").then((r) => r.data).catch(() => null); await loadDisplays(); }, [loadDisplays]);
  useEffect(() => { loadMasters(); findDisplays(); const iv = setInterval(loadMasters, 3000); return () => clearInterval(iv); }, [loadMasters, findDisplays]);

  const run = async (fn, ok) => { try { await fn(); if (ok) toast.success(ok); await loadDisplays(); } catch (e) { toast.error(errMsg(e)); } loadGroups().catch(() => {}); };
  const patch = (id, body) => run(() => api.patch(`/registry/screens/${id}`, body), t("saved"));
  const act = (id, action) => {
    if ((action === "reboot" || action === "restart_kiosk") && !window.confirm(t(action === "reboot" ? "confirmReboot" : "confirmKiosk"))) return;
    run(() => api.post(`/registry/screens/${id}/action`, { action }), `${t(`ra_${action}`)} ✓`);
  };
  const remove = (id) => window.confirm(t("confirmDelete")) && run(() => api.delete(`/registry/screens/${id}`));
  const bulk = (action) => {
    if (action === "remove" && !window.confirm(t("confirmDelete"))) return;
    run(async () => { const { data } = await api.post("/registry/screens/bulk", { ids: sel, action, master_id: bulkMaster || null }); if (Object.keys(data.errors).length) toast.error(`${Object.keys(data.errors).length} ${t("failed")}`); setSel([]); }, t("saved"));
  };

  const list = useMemo(() => screens.filter((d) => match(d, filter) && (!q || `${d.name} ${d.id} ${d.short_code} ${d.ip} ${groups.find((g) => g.id === d.group)?.name || ""}`.toLowerCase().includes(q.toLowerCase()))), [screens, filter, q, groups]);
  const pending = screens.filter((d) => d.status === "pending");
  const activeMasters = masters.filter((m) => !m.blocked).map((m, _, all) => ({ ...m, name: all.filter((x) => x.name === m.name).length > 1 ? `${m.name} · ${m.id}` : m.name }));
  const toggle = (id) => setSel((s) => (s.includes(id) ? s.filter((x) => x !== id) : [...s, id]));

  return (
    <div className="space-y-5 tt-fade" data-testid="registry-page">
      <div className="flex flex-wrap items-end gap-3">
        <div className="flex-1 min-w-[220px]">
          <div className="tt-eyebrow">{t("registryTitle")}</div>
          <h1 className="tt-h1 text-4xl mt-1">{screens.filter((d) => d.online).length} / {screens.length} {t("online")}</h1>
        </div>
        <button data-testid="find-displays-button" className="tt-btn tt-btn-orange" onClick={() => run(findDisplays, t("found"))}><Radar className="w-5 h-5" />{t("findDisplays")}</button>
        <button data-testid="find-masters-button" className="tt-btn tt-btn-navy" onClick={() => run(loadMasters, t("found"))}><Server className="w-5 h-5" />{t("findMasters")}</button>
      </div>
      <div className="tt-rule" />

      {pending.length > 0 && (
        <div className="tt-card p-4 border-[#FFD000]" data-testid="pending-requests">
          <div className="tt-eyebrow mb-3">{t("pendingRequests")} ({pending.length})</div>
          <div className="grid sm:grid-cols-2 xl:grid-cols-4 gap-3">
            {pending.map((d) => (
              <div key={d.id} className="rounded-xl border-2 border-[#E2E8F0] p-3" data-testid={`pending-card-${d.id}`}>
                <div className="font-bold">{d.name}</div>
                <div className="text-xs text-[#5A6E85] font-mono">{d.short_code} · {d.ip} · {d.device_type}</div>
                <div className="flex gap-1 mt-2">
                  <button data-testid={`pending-approve-${d.id}`} className="tt-btn tt-btn-orange tt-btn-sm flex-1" onClick={() => act(d.id, "approve")}><Check className="w-4 h-4" />{t("approve")}</button>
                  <Btn tid={`pending-identify-${d.id}`} title={t("identify")} disabled={!d.online} onClick={() => act(d.id, "identify")}><Fingerprint className="w-4 h-4" /></Btn>
                  <Btn tid={`pending-reject-${d.id}`} title={t("reject")} onClick={() => act(d.id, "reject")}><X className="w-4 h-4" /></Btn>
                  <Btn tid={`pending-block-${d.id}`} title={t("block")} onClick={() => act(d.id, "block")}><Ban className="w-4 h-4 text-red-600" /></Btn>
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      <div className="grid grid-cols-1 2xl:grid-cols-[minmax(0,1fr)_400px] gap-5 items-start">
        <div className="space-y-3 min-w-0">
          <div className="flex flex-wrap gap-2 items-center">
            {FILTERS.map((f) => (
              <button key={f} data-testid={`screen-filter-${f}`} onClick={() => setFilter(f)} className={`tt-btn tt-btn-light tt-btn-sm ${filter === f ? "tt-btn-sel" : ""}`}>
                {t(`f_${f}`)} <span className="opacity-70">{screens.filter((d) => match(d, f)).length}</span>
              </button>
            ))}
            <div className="relative ml-auto w-full sm:w-auto">
              <Search className="w-4 h-4 absolute left-3 top-3.5 text-[#5A6E85]" />
              <input data-testid="screen-search-input" className="tt-input !min-h-[44px] !pl-9 w-full sm:w-64" placeholder={t("searchScreens")} value={q} onChange={(e) => setQ(e.target.value)} />
            </div>
          </div>
          {sel.length > 0 && (
            <div className="tt-card p-3 flex flex-wrap gap-2 items-center bg-[#0B1528] !border-[#0B1528] text-white" data-testid="bulk-bar">
              <span className="font-bold text-sm mr-2">{sel.length} {t("selected")}</span>
              <button data-testid="bulk-approve" className="tt-btn tt-btn-orange tt-btn-sm" onClick={() => bulk("approve")}>{t("approve")}</button>
              <select data-testid="bulk-master-select" className="tt-input !min-h-[40px] !w-48 text-[#0B1528]" value={bulkMaster} onChange={(e) => setBulkMaster(e.target.value)}>
                <option value="">{t("chooseMaster")}</option>{activeMasters.map((m) => <option key={m.id} value={m.id}>{m.name}</option>)}
              </select>
              <button data-testid="bulk-assign" className="tt-btn tt-btn-light tt-btn-sm" disabled={!bulkMaster} onClick={() => bulk("assign")}>{t("assign")}</button>
              <button data-testid="bulk-unassign" className="tt-btn tt-btn-light tt-btn-sm" onClick={() => bulk("unassign")}>{t("unassign")}</button>
              <select data-testid="bulk-group-select" className="tt-input !min-h-[40px] !w-44 text-[#0B1528]" value={bulkGroup} onChange={(e) => setBulkGroup(e.target.value)}>
                <option value="">{t("noGroup")}</option>{groups.map((g) => <option key={g.id} value={g.id}>{g.name}</option>)}
              </select>
              <button data-testid="bulk-set-group" className="tt-btn tt-btn-light tt-btn-sm" onClick={() => run(async () => { await Promise.all(sel.map((id) => api.patch(`/registry/screens/${id}`, { group: bulkGroup }))); setSel([]); }, t("saved"))}>{t("setGroup")}</button>
              <button data-testid="bulk-identify" className="tt-btn tt-btn-light tt-btn-sm" onClick={() => bulk("identify")}>{t("identify")}</button>
              <button data-testid="bulk-block" className="tt-btn tt-btn-light tt-btn-sm" onClick={() => bulk("block")}>{t("block")}</button>
              <button data-testid="bulk-remove" className="tt-btn tt-btn-light tt-btn-sm" onClick={() => bulk("remove")}><Trash2 className="w-4 h-4 text-red-600" /></button>
            </div>
          )}
          {list.length === 0 ? (
            <div className="tt-card p-12 text-center" data-testid="displays-empty-state">
              <MonitorOff className="w-12 h-12 mx-auto text-[#FF5E1A]" />
              <div className="tt-h1 text-2xl mt-4">{t("noDisplays")}</div>
              <p className="text-[#5A6E85] mt-2">{t("noScreensSub")} <b className="font-mono">{window.location.origin}/screen</b></p>
            </div>
          ) : (
            <div className="tt-card overflow-x-auto tt-scroll">
              <table className="w-full text-sm" data-testid="screens-table">
                <thead><tr className="text-left">
                  <th className="px-3 py-3 border-b border-[#E2E8F0]"><input type="checkbox" data-testid="screen-select-all" checked={sel.length > 0 && sel.length === list.length} onChange={(e) => setSel(e.target.checked ? list.map((d) => d.id) : [])} /></th>
                  {["name", "id", "authStatus", "status", "assignedMaster", "group", "profile", "ip", "deviceType", "resolution", "latency", "syncAcc", "lastContact", "watchdog", "actions"].map((c) => <th key={c} className="tt-eyebrow px-3 py-3 whitespace-nowrap border-b border-[#E2E8F0]">{t(c)}</th>)}
                </tr></thead>
                <tbody>
                  {list.map((d) => (
                    <tr key={d.id} className="border-b border-[#E2E8F0] last:border-0 hover:bg-[#F4F6F9]" data-testid={`screen-row-${d.id}`}>
                      <td className="px-3 py-2"><input type="checkbox" data-testid={`screen-select-${d.id}`} checked={sel.includes(d.id)} onChange={() => toggle(d.id)} /></td>
                      <td className="px-3 py-2"><NameCell d={d} onSave={(b) => patch(d.id, b)} /></td>
                      <td className="px-3 py-2 font-mono text-xs whitespace-nowrap"><b>{d.short_code}</b><div className="text-[#5A6E85]">{d.id.slice(0, 8)}…</div></td>
                      <td className="px-3 py-2"><span data-testid={`screen-auth-${d.id}`} className={`px-2.5 py-1 rounded-full text-xs font-bold uppercase ${STATUS_TONE[d.status]}`}>{t(d.status)}</span>{d.blackout && <span data-testid={`screen-blackout-badge-${d.id}`} className="ml-1 px-2 py-1 rounded-full text-xs font-bold uppercase bg-[#0B1528] text-white">{t("blackedOut")}</span>}</td>
                      <td className="px-3 py-2"><span data-testid={`screen-online-${d.id}`} className="inline-flex items-center gap-1.5 text-xs font-bold"><span className={`w-2 h-2 rounded-full ${d.online ? "bg-green-500" : "bg-red-500"}`} />{d.online ? t("online") : t("offline")}</span></td>
                      <td className="px-3 py-2">
                        <select data-testid={`screen-master-select-${d.id}`} disabled={d.status !== "approved"} className="tt-input !min-h-[38px] w-48 min-w-[12rem]" value={d.master_id || ""} onChange={(e) => patch(d.id, { master_id: e.target.value || null })}>
                          <option value="">{t("unassignedOpt")}</option>
                          {activeMasters.map((m) => <option key={m.id} value={m.id}>{m.name}{m.online ? "" : ` (${t("offline")})`}</option>)}
                        </select>
                      </td>
                      <td className="px-3 py-2">
                        <select data-testid={`screen-group-select-${d.id}`} className="tt-input !min-h-[38px] w-40 min-w-[10rem]" value={d.group || ""} onChange={(e) => patch(d.id, { group: e.target.value })}>
                          <option value="">{t("noGroup")}</option>{groups.map((g) => <option key={g.id} value={g.id}>{g.name}</option>)}
                        </select>
                      </td>
                      <td className="px-3 py-2">
                        <select data-testid={`screen-profile-select-${d.id}`} className="tt-input !min-h-[38px] w-36 min-w-[9rem]" value={d.profile_id || ""} onChange={(e) => patch(d.id, { profile_id: e.target.value || null })}>
                          <option value="">{t("default")}</option>{profiles.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
                        </select>
                      </td>
                      <td className="px-3 py-2 font-mono text-xs">{d.ip || "–"}</td>
                      <td className="px-3 py-2 text-xs">{d.device_type || "–"}</td>
                      <td className="px-3 py-2 text-xs">{d.viewport || d.resolution || "–"}</td>
                      <td className="px-3 py-2 text-xs tabular-nums">{d.online && d.latency_ms != null ? `${d.latency_ms} ms` : "–"}</td>
                      <td className="px-3 py-2 text-xs tabular-nums" data-testid={`screen-sync-${d.id}`}>{d.online && d.sync_accuracy_ms != null ? `±${d.sync_accuracy_ms} ms` : "–"}</td>
                      <td className="px-3 py-2 text-xs whitespace-nowrap">{ago(d.last_contact || d.last_seen)}</td>
                      <td className="px-3 py-2 text-xs whitespace-nowrap">{d.online && d.agent ? <span className="inline-flex items-center gap-1 text-green-700 font-bold"><ShieldCheck className="w-3.5 h-3.5" />{t("agentOn")}</span> : t("browserOnly")}{d.recoveries > 0 && <div className="text-[#E64C09]">{d.recoveries}× {t("recovered")}</div>}</td>
                      <td className="px-3 py-2">
                        <div className="flex gap-1">
                          {d.status !== "approved" && d.status !== "blocked" && <Btn tid={`screen-approve-${d.id}`} title={t("approve")} onClick={() => act(d.id, "approve")} tone="!border-[#FF5E1A]"><Check className="w-4 h-4 text-[#E64C09]" /></Btn>}
                          {d.status === "pending" && <Btn tid={`screen-reject-${d.id}`} title={t("reject")} onClick={() => act(d.id, "reject")}><X className="w-4 h-4" /></Btn>}
                          {d.master_id && <Btn tid={`screen-unassign-${d.id}`} title={t("unassign")} onClick={() => act(d.id, "unassign")}><Unlink className="w-4 h-4" /></Btn>}
                          <Btn tid={`screen-blackout-${d.id}`} title={d.blackout ? t("screenShow") : t("screenBlackout")} onClick={() => act(d.id, d.blackout ? "show" : "blackout")} tone={d.blackout ? "!bg-[#0B1528] !border-[#0B1528]" : ""}>{d.blackout ? <Eye className="w-4 h-4 text-white" /> : <EyeOff className="w-4 h-4" />}</Btn>
                          <Btn tid={`screen-identify-${d.id}`} title={t("identify")} disabled={!d.online} onClick={() => act(d.id, "identify")}><Fingerprint className="w-4 h-4" /></Btn>
                          <Btn tid={`screen-identify-off-${d.id}`} title={t("identifyOff")} disabled={!d.online} onClick={() => act(d.id, "identify_off")}><X className="w-4 h-4 text-[#5A6E85]" /></Btn>
                          <Btn tid={`screen-refresh-${d.id}`} title={t("refresh")} disabled={!d.online} onClick={() => act(d.id, "refresh")}><RefreshCw className="w-4 h-4" /></Btn>
                          <Btn tid={`screen-kiosk-${d.id}`} title={t("restartKiosk")} disabled={!d.online || !d.agent} onClick={() => act(d.id, "restart_kiosk")}><AppWindow className="w-4 h-4" /></Btn>
                          <Btn tid={`screen-reboot-${d.id}`} title={t("rebootDevice")} disabled={!d.online || !d.agent} onClick={() => act(d.id, "reboot")}><Power className="w-4 h-4 text-[#E64C09]" /></Btn>
                          <Btn tid={`screen-block-${d.id}`} title={d.status === "blocked" ? t("unblock") : t("block")} onClick={() => act(d.id, d.status === "blocked" ? "unblock" : "block")}><Ban className="w-4 h-4" /></Btn>
                          <Btn tid={`screen-remove-${d.id}`} title={t("remove")} onClick={() => remove(d.id)}><Trash2 className="w-4 h-4 text-red-600" /></Btn>
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
        <div className="space-y-5 min-w-0">
          <GroupsPanel groups={groups} masters={activeMasters} reload={() => { loadGroups().catch(() => {}); loadDisplays(); }} />
          <MastersPanel masters={masters} reload={loadMasters} settings={settings} />
        </div>
      </div>
    </div>
  );
}
