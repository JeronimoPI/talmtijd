import { useCallback, useEffect, useRef, useState } from "react";
import { toast } from "sonner";
import { Download, History, Loader2, PackageCheck, RotateCcw, Trash2, Upload } from "lucide-react";
import { useI18n } from "../../lib/i18n";
import { BACKEND, api, errMsg } from "../../lib/api";
import { useMaster } from "./MasterContext";

const fmt = (iso) => (iso ? new Date(iso).toLocaleString() : "–");

export default function Updates() {
  const { t } = useI18n();
  const { state } = useMaster();
  const [u, setU] = useState(null);
  const [busy, setBusy] = useState(false);
  const ref = useRef();
  const load = useCallback(async () => setU((await api.get("/updates")).data), []);
  useEffect(() => {
    load().catch(() => {});
    const iv = setInterval(() => load().catch(() => {}), 3000);  // keeps polling while the server restarts
    return () => clearInterval(iv);
  }, [load]);

  const upload = async (file) => {
    const fd = new FormData();
    fd.append("file", file);
    setBusy(true);
    try { const { data } = await api.post("/updates/upload", fd); toast.success(`${t("pkgValid")} ${data.version}`); await load(); } catch (e) { toast.error(`${t("pkgInvalid")}: ${t(`ue_${String(errMsg(e)).split(":")[0]}`)}`); }
    setBusy(false);
  };
  const start = async (path, body, msg) => {
    const running = state?.status === "running";
    if (!window.confirm(`${msg}\n\n${t("updConfirmNote")}${running ? `\n\n${t("updTimerRunning")}` : ""}`)) return;
    try { await api.post(path, { ...body, confirm: true, force: running }); toast.success(t("updStarted")); await load(); } catch (e) { toast.error(errMsg(e)); }
  };
  if (!u) return <div className="tt-eyebrow">…</div>;
  const st = u.status || {};
  const running = st.state === "running";

  return (
    <div className="space-y-5 tt-fade" data-testid="updates-page">
      <div className="flex flex-wrap items-end gap-3">
        <div className="flex-1"><div className="tt-eyebrow">{t("tabUpdates")}</div><h1 className="tt-h1 text-4xl mt-1" data-testid="updates-current-version">v{u.current_version}</h1></div>
        <button data-testid="update-upload-button" className="tt-btn tt-btn-orange" disabled={busy || running} onClick={() => ref.current.click()}>
          {busy ? <Loader2 className="w-5 h-5 animate-spin" /> : <Upload className="w-5 h-5" />}{t("uploadPkg")}
        </button>
        <input ref={ref} type="file" accept=".zip,.tgz,.tar.gz" className="hidden" data-testid="update-file-input" onChange={(e) => { if (e.target.files[0]) upload(e.target.files[0]); e.target.value = ""; }} />
      </div>
      <div className="tt-rule" />
      {!u.can_apply && <div className="tt-card p-4 text-sm border-[#FFD000]" data-testid="updates-not-configured"><b>{t("updNotAvailable")}</b> {t(`upd_${u.reason}`)}</div>}
      {st.state && st.state !== "idle" && (
        <div className={`tt-card p-4 ${st.state === "success" ? "border-green-500" : st.state === "running" ? "border-[#FF5E1A]" : "border-red-500"}`} data-testid="update-status-card">
          <div className="flex items-center gap-2 font-bold">{running && <Loader2 className="w-4 h-4 animate-spin" />}{t(`us_${st.state}`)} · {st.mode} → v{st.target_version}</div>
          <div className="text-xs text-[#5A6E85] mt-1">{t("step")}: {st.step} · {fmt(st.updated || st.started)}{st.error ? ` · ${st.error}` : ""}</div>
        </div>
      )}
      <div className="grid xl:grid-cols-2 gap-5 items-start">
        <div className="tt-card p-5" data-testid="staged-packages">
          <div className="flex items-center gap-2 mb-3"><PackageCheck className="w-5 h-5 text-[#FF5E1A]" /><span className="tt-h1 text-base">{t("stagedPkgs")}</span></div>
          {u.staged.length === 0 && <div className="text-sm text-[#5A6E85]">{t("noStaged")}</div>}
          {u.staged.map((p) => (
            <div key={p.version} className="rounded-xl border-2 border-[#E2E8F0] p-3 mb-2" data-testid={`staged-${p.version}`}>
              <div className="flex items-center gap-2">
                <span className="tt-h1 text-lg flex-1">v{p.version}</span>
                {!p.newer && <span className="text-xs font-bold text-[#E64C09]">{t("notNewer")}</span>}
                <button data-testid={`update-install-${p.version}`} className="tt-btn tt-btn-orange tt-btn-sm" disabled={!u.can_apply || running} onClick={() => start("/updates/apply", { version: p.version }, `${t("confirmInstall")} v${p.version}?`)}>{t("install")}</button>
                <button className="tt-btn tt-btn-light tt-btn-sm !px-2.5" onClick={() => api.delete(`/updates/staged/${p.version}`).then(load)}><Trash2 className="w-4 h-4" /></button>
              </div>
              <div className="text-xs text-[#5A6E85] mt-1">{fmt(p.created)} · {p.files} {t("files")} · {t("checksumOk")}</div>
              {p.notes && <div className="text-sm mt-1">{p.notes}</div>}
            </div>
          ))}
        </div>
        <div className="tt-card p-5" data-testid="update-backups">
          <div className="flex items-center gap-2 mb-3"><RotateCcw className="w-5 h-5 text-[#FF5E1A]" /><span className="tt-h1 text-base">{t("backupsRollback")}</span></div>
          {u.backups.length === 0 && <div className="text-sm text-[#5A6E85]">{t("noBackups")}</div>}
          {u.backups.map((b) => (
            <div key={b.id} className="flex items-center gap-2 py-2 border-b border-[#E2E8F0] last:border-0" data-testid={`backup-${b.id}`}>
              <span className="font-bold">v{b.version}</span><span className="text-xs text-[#5A6E85] flex-1">{fmt(b.created)}</span>
              {b.has_settings && <a className="tt-btn tt-btn-light tt-btn-sm !px-2.5" title={t("download")} href={`${BACKEND}/api/updates/backups/${b.id}/settings`} onClick={(e) => { e.preventDefault(); api.get(`/updates/backups/${b.id}/settings`).then((r) => { const a = document.createElement("a"); a.href = URL.createObjectURL(new Blob([JSON.stringify(r.data)])); a.download = `settings-${b.id}.json`; a.click(); }); }}><Download className="w-4 h-4" /></a>}
              <button data-testid={`rollback-${b.id}`} className="tt-btn tt-btn-navy tt-btn-sm" disabled={!u.can_apply || running} onClick={() => start("/updates/rollback", { backup_id: b.id }, `${t("confirmRollback")} v${b.version}?`)}>{t("rollback")}</button>
            </div>
          ))}
          <div className="flex items-center gap-2 mt-5 mb-2"><History className="w-4 h-4 text-[#FF5E1A]" /><span className="tt-eyebrow">{t("history")}</span></div>
          {u.history.map((h, i) => <div key={i} className="text-xs py-1">{fmt(h.updated)} · {h.mode} {h.from_version} → {h.target_version} · <b>{t(`us_${h.state}`)}</b></div>)}
        </div>
      </div>
      <p className="text-xs text-[#5A6E85]">{t("updHowTo")}</p>
    </div>
  );
}
