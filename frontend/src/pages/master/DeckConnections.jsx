import { useCallback, useEffect, useState } from "react";
import { toast } from "sonner";
import { Download, Fingerprint, Search, Usb } from "lucide-react";
import { Section } from "../../components/Form";
import { useI18n } from "../../lib/i18n";
import { BACKEND, TOKEN_KEY, api, errMsg } from "../../lib/api";

const METHODS = ["usb", "hub", "elgato", "satellite"];
const fmtTs = (s) => (s ? new Date(s * 1000).toLocaleTimeString() : "–");

const UsbPanel = ({ t }) => {
  const [scan, setScan] = useState(null);
  const [busy, setBusy] = useState(false);
  const find = async () => { setBusy(true); try { setScan((await api.post("/streamdeck/scan")).data); } catch (e) { toast.error(errMsg(e)); } setBusy(false); };
  return (
    <div data-testid="deck-usb-panel">
      <button data-testid="find-stream-decks-button" className="tt-btn tt-btn-orange" disabled={busy} onClick={find}><Search className="w-4 h-4" />{t("findDecks")}</button>
      {scan && (
        <div className="mt-4 space-y-2">
          <div className="text-sm" data-testid="deck-diagnosis"><b>{t(`dg_${scan.diagnosis}`)}</b> · {t("hostComputer")}: {scan.host || "–"}{scan.error ? ` · ${scan.error}` : ""}</div>
          {scan.conflicts?.length > 0 && <div className="text-sm text-[#B45309]" data-testid="deck-conflicts">{t("deckConflicts")}: {scan.conflicts.join(", ")}</div>}
          {scan.devices.map((d) => (
            <div key={d.serial} className="rounded-xl border-2 border-[#E2E8F0] p-3 text-sm flex flex-wrap gap-x-4 gap-y-1 items-center" data-testid={`usb-deck-${d.serial}`}>
              <Usb className="w-4 h-4 text-[#FF5E1A]" /><b>{d.deck_type}</b><span>{t("serial")}: {d.serial}</span><span>VID/PID: {d.vendor_id}/{d.product_id}</span>
              <span>{d.keys} {t("keys")}</span><span>FW: {d.firmware || "–"}</span><span>USB · {t("dg_operational")}</span><span>{t("lastIo")}: {fmtTs(d.last_io)}</span>
              <button data-testid={`usb-deck-identify-${d.serial}`} className="tt-btn tt-btn-light tt-btn-sm ml-auto" onClick={() => api.post("/streamdeck/identify", { serial: d.serial })}><Fingerprint className="w-4 h-4" /></button>
            </div>
          ))}
          {scan.failed?.map((f) => <div key={f.path} className="text-sm text-red-700" data-testid="deck-failed">{t(`dg_${f.category}`)}: {f.message}</div>)}
        </div>
      )}
    </div>
  );
};

const NetDeckRow = ({ d, masters, t, reload }) => {
  const run = async (fn) => { try { await fn(); } catch (e) { toast.error(errMsg(e)); } reload(); };
  const act = (action) => run(() => api.post(`/registry/decks/${d.id}/action`, { action }));
  return (
    <tr className="border-t border-[#E2E8F0]" data-testid={`net-deck-${d.id}`}>
      <td className="px-2 py-2"><input className="tt-input !min-h-[34px] w-36" defaultValue={d.name} data-testid={`net-deck-name-${d.id}`}
        onBlur={(e) => e.target.value.trim() && e.target.value !== d.name && run(() => api.patch(`/registry/decks/${d.id}`, { name: e.target.value.trim() }))} /></td>
      <td className="px-2 py-2 text-xs">{d.deck_type || d.model}<br />{d.source} · {d.host || "–"}</td>
      <td className="px-2 py-2 text-xs">{d.online ? `${t("online")}${d.latency_ms != null ? ` · ${d.latency_ms} ms` : ""}` : t("offline")}</td>
      <td className="px-2 py-2 text-xs font-bold uppercase">{t(d.status)}</td>
      <td className="px-2 py-2">
        <select data-testid={`net-deck-master-${d.id}`} disabled={d.status !== "approved"} className="tt-input !min-h-[34px] w-40" value={d.master_id || ""}
          onChange={(e) => run(() => (e.target.value ? api.patch(`/registry/decks/${d.id}`, { master_id: e.target.value }) : api.post(`/registry/decks/${d.id}/action`, { action: "unassign" })))}>
          <option value="">{t("unassignedOpt")}</option>{masters.map((m) => <option key={m.id} value={m.id}>{m.name}</option>)}
        </select>
      </td>
      <td className="px-2 py-2 whitespace-nowrap">
        {d.status !== "approved" && d.status !== "blocked" && <button data-testid={`net-deck-approve-${d.id}`} className="tt-btn tt-btn-orange tt-btn-sm mr-1" onClick={() => act("approve")}>{t("approve")}</button>}
        <button data-testid={`net-deck-identify-${d.id}`} className="tt-btn tt-btn-light tt-btn-sm mr-1" onClick={() => act("identify")}><Fingerprint className="w-4 h-4" /></button>
        <button data-testid={`net-deck-block-${d.id}`} className="tt-btn tt-btn-light tt-btn-sm mr-1" onClick={() => act(d.status === "blocked" ? "unblock" : "block")}>{d.status === "blocked" ? t("unblock") : t("block")}</button>
        <button data-testid={`net-deck-remove-${d.id}`} className="tt-btn tt-btn-light tt-btn-sm" onClick={() => window.confirm(t("remove") + "?") && act("remove")}>{t("remove")}</button>
      </td>
    </tr>
  );
};

const NetPanel = ({ t, source }) => {
  const [decks, setDecks] = useState([]);
  const [masters, setMasters] = useState([]);
  const load = useCallback(async () => {
    setDecks((await api.get("/registry/decks")).data.filter((d) => d.source === source));
    setMasters((await api.get("/registry/masters")).data);
  }, [source]);
  useEffect(() => { load().catch(() => {}); const iv = setInterval(() => load().catch(() => {}), 3000); return () => clearInterval(iv); }, [load]);
  return (
    <div className="overflow-x-auto tt-scroll mt-3" data-testid={`net-decks-${source}`}>
      {decks.length === 0 ? <p className="text-sm text-[#5A6E85]">{t(source === "hub" ? "noHubDecks" : "noSatDecks")}</p> : (
        <table className="w-full text-sm"><tbody>{decks.map((d) => <NetDeckRow key={d.id} d={d} masters={masters} t={t} reload={load} />)}</tbody></table>
      )}
    </div>
  );
};

const SatPanel = ({ t }) => {
  const [s, setS] = useState(null);
  useEffect(() => { api.get("/streamdeck/satellite").then((r) => setS(r.data)).catch(() => {}); }, []);
  if (!s) return null;
  const put = async (patch) => { try { setS((await api.put("/streamdeck/satellite", { ...s, ...patch })).data); } catch (e) { toast.error(errMsg(e)); } };
  return (
    <div data-testid="deck-satellite-panel">
      <p className="text-xs text-[#B45309]">{t("satWarning")}</p>
      <div className="flex flex-wrap gap-2 items-center mt-2">
        <button data-testid="satellite-toggle-button" className={`tt-btn tt-btn-sm ${s.enabled ? "tt-btn-orange" : "tt-btn-light"}`} onClick={() => put({ enabled: !s.enabled })}>{s.enabled ? t("satOn") : t("satOff")}</button>
        <input data-testid="satellite-port-input" type="number" className="tt-input !min-h-[36px] !w-28" defaultValue={s.port} onBlur={(e) => Number(e.target.value) !== s.port && put({ port: Number(e.target.value) })} />
        <span className={`px-3 py-1 text-xs font-bold uppercase tracking-wider border ${s.running ? "bg-[#E8F7EE] border-[#1F9D55] text-[#1F7A45]" : "bg-[#F1F4F8] border-[#C9D3DF] text-[#5A6E85]"}`} data-testid="satellite-running">{s.running ? `TCP ${s.port} ${t("active")}` : t("inactive")}</span>
      </div>
      <NetPanel t={t} source="satellite" />
    </div>
  );
};

const ElgatoPanel = ({ t }) => {
  const download = async () => {
    const r = await fetch(`${BACKEND}/api/streamdeck/elgato-plugin`, { headers: { Authorization: `Bearer ${localStorage.getItem(TOKEN_KEY)}` } });
    const url = URL.createObjectURL(await r.blob());
    Object.assign(document.createElement("a"), { href: url, download: "be.atletiekevents.talmtijd.streamDeckPlugin" }).click();
  };
  return (
    <div data-testid="deck-elgato-panel">
      <p className="text-sm text-[#5A6E85]">{t("elgatoHint")}</p>
      <button data-testid="elgato-plugin-download-button" className="tt-btn tt-btn-navy tt-btn-sm mt-2" onClick={download}><Download className="w-4 h-4" />{t("elgatoDownload")}</button>
    </div>
  );
};

export const DeckConnections = () => {
  const { t } = useI18n();
  const [m, setM] = useState("usb");
  return (
    <Section title={t("deckConnection")}>
      <div className="flex flex-wrap gap-2 mb-4" data-testid="deck-method-selector">
        {METHODS.map((x) => <button key={x} data-testid={`deck-method-${x}`} onClick={() => setM(x)} className={`tt-btn tt-btn-sm ${m === x ? "tt-btn-orange" : "tt-btn-light"}`}>{t(`dm_${x}`)}</button>)}
      </div>
      {m === "usb" && <UsbPanel t={t} />}
      {m === "hub" && <><p className="text-sm text-[#5A6E85]">{t("hubHint")}</p><pre className="bg-[#0B1528] text-white/90 rounded-lg p-2 text-xs mt-2 overflow-x-auto">Talmtijd --hub --registry http://{window.location.hostname}{window.location.port && window.location.port !== "80" ? `:${window.location.port}` : ""}</pre><NetPanel t={t} source="hub" /></>}
      {m === "elgato" && <ElgatoPanel t={t} />}
      {m === "satellite" && <SatPanel t={t} />}
    </Section>
  );
};
