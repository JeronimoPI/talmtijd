import { useState } from "react";
import { toast } from "sonner";
import { Check, Eye, EyeOff, Fingerprint, Layers, Plus, Trash2 } from "lucide-react";
import { useI18n } from "../../lib/i18n";
import { api, errMsg } from "../../lib/api";

const GroupRow = ({ g, masters, run, t }) => (
  <div className="rounded-xl border-2 border-[#E2E8F0] p-3" data-testid={`group-row-${g.id}`}>
    <div className="flex items-center gap-2">
      <input key={g.name} data-testid={`group-name-input-${g.id}`} className="tt-input !min-h-[36px] font-bold flex-1 min-w-0" defaultValue={g.name} maxLength={40}
        onBlur={async (e) => {
          const el = e.target;
          const v = el.value.trim();
          if (!v || v === g.name) { el.value = g.name; return; }
          if (!(await run(() => api.patch(`/registry/groups/${g.id}`, { name: v })))) el.value = g.name;
        }} />
      <span className="text-xs text-[#5A6E85] whitespace-nowrap" data-testid={`group-count-${g.id}`}>{g.online}/{g.count} {t("members")}</span>
    </div>
    <select data-testid={`group-master-select-${g.id}`} title={t("groupAssignHint")} disabled={!g.count} className="tt-input !min-h-[38px] w-full mt-2"
      value={g.master_id === "mixed" ? "mixed" : g.master_id || ""}
      onChange={(e) => e.target.value !== "mixed" && run(() => api.post(`/registry/groups/${g.id}/action`, e.target.value ? { action: "assign", master_id: e.target.value } : { action: "unassign" }))}>
      {g.master_id === "mixed" && <option value="mixed">{t("mixed")}</option>}
      <option value="">{t("unassignedOpt")}</option>
      {masters.map((m) => <option key={m.id} value={m.id}>{m.name}{m.online ? "" : ` (${t("offline")})`}</option>)}
    </select>
    <div className="flex flex-wrap gap-1 mt-2">
      <button data-testid={`group-blackout-${g.id}`} disabled={!g.count} onClick={() => run(() => api.post(`/registry/groups/${g.id}/action`, { action: g.blackout ? "show" : "blackout" }))}
        className={`tt-btn tt-btn-sm flex-1 min-w-[9rem] ${g.blackout ? "tt-btn-orange" : "tt-btn-navy"}`}>
        {g.blackout ? <Eye className="w-4 h-4" /> : <EyeOff className="w-4 h-4" />}{g.blackout ? t("groupShow") : t("groupBlackout")}
      </button>
      <button data-testid={`group-approve-${g.id}`} title={t("approveGroup")} disabled={!g.count} className="tt-btn tt-btn-light tt-btn-sm !px-2.5" onClick={() => run(() => api.post(`/registry/groups/${g.id}/action`, { action: "approve" }))}><Check className="w-4 h-4" /></button>
      <button data-testid={`group-identify-${g.id}`} title={t("identifyGroup")} disabled={!g.online} className="tt-btn tt-btn-light tt-btn-sm !px-2.5" onClick={() => run(() => api.post(`/registry/groups/${g.id}/action`, { action: "identify" }))}><Fingerprint className="w-4 h-4" /></button>
      <button data-testid={`group-delete-${g.id}`} title={t("remove")} className="tt-btn tt-btn-light tt-btn-sm !px-2.5" onClick={() => window.confirm(t("deleteGroupConfirm")) && run(() => api.delete(`/registry/groups/${g.id}`))}><Trash2 className="w-4 h-4 text-red-600" /></button>
    </div>
  </div>
);

export const GroupsPanel = ({ groups, masters, reload }) => {
  const { t } = useI18n();
  const [name, setName] = useState("");
  const run = async (fn) => {
    try {
      const r = await fn();
      const errs = Object.keys(r?.data?.errors || {}).length;
      if (errs) toast.error(`${errs} ${t("failed")}`); else toast.success(t("saved"));
    } catch (e) {
      toast.error(e.response?.data?.detail === "group_exists" ? t("ge_group_exists") : errMsg(e));
      reload();
      return false;
    }
    reload();
    return true;
  };
  const add = async (e) => { e.preventDefault(); if (name.trim() && (await run(() => api.post("/registry/groups", { name: name.trim() })))) setName(""); };
  return (
    <div className="tt-card p-5" data-testid="groups-panel">
      <div className="flex items-center gap-2 mb-3"><Layers className="w-5 h-5 text-[#FF5E1A]" /><span className="tt-h1 text-base flex-1">{t("groups")}</span></div>
      <form className="flex flex-wrap gap-2 mb-3" onSubmit={add}>
        <input data-testid="group-create-input" className="tt-input !min-h-[40px] flex-1 min-w-[10rem]" maxLength={40} placeholder={t("groupName")} value={name} onChange={(e) => setName(e.target.value)} />
        <button data-testid="group-create-button" type="submit" disabled={!name.trim()} className="tt-btn tt-btn-orange tt-btn-sm"><Plus className="w-4 h-4" />{t("addGroup")}</button>
      </form>
      {groups.length === 0 ? <p className="text-sm text-[#5A6E85]" data-testid="groups-empty">{t("noGroups")}</p>
        : <div className="space-y-2">{groups.map((g) => <GroupRow key={g.id} g={g} masters={masters} run={run} t={t} />)}</div>}
    </div>
  );
};
