import { useCallback, useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import axios from "axios";
import { AlertTriangle, CheckCircle2, Link2, Loader2, Radar, RefreshCw, Unlink, XCircle } from "lucide-react";
import { LangToggle, Logo } from "../components/Brand";
import { useI18n } from "../lib/i18n";
import { BACKEND, ROLE_KEY, loadClient, saveClient } from "../lib/api";
import { fetchMasters, guessPrefix, mergeMasters, scanSubnet } from "../lib/discovery";

const norm = (a) => {
  const v = a.trim().replace(/\/$/, "");
  return /^https?:\/\//.test(v) ? v : `http://${v}`;
};

const MasterCard = ({ m, selected, paired, onPick }) => {
  const { t } = useI18n();
  return (
    <button data-testid={`discovered-master-${m.master_id}`} onClick={() => onPick(m)}
      className={`w-full text-left rounded-xl border-2 p-4 transition-colors ${selected ? "border-[#FF5E1A] bg-[#FF5E1A]/5" : "border-[#E2E8F0] hover:border-[#0B1528]"}`}>
      <div className="flex items-center gap-2 flex-wrap">
        <span className="tt-h1 text-lg">{m.master_name}</span>
        <span className="tt-eyebrow">{m.event_name}</span>
        {paired && <span className="text-[10px] font-bold uppercase tracking-wider bg-green-100 text-green-800 px-2 py-0.5 rounded-full">{t("paired")}</span>}
        {m.duplicate_id && <span className="text-[10px] font-bold uppercase tracking-wider bg-red-100 text-red-700 px-2 py-0.5 rounded-full flex items-center gap-1"><AlertTriangle className="w-3 h-3" />{t("dupId")}</span>}
      </div>
      <div className="mt-1 text-xs text-[#5A6E85] font-mono">{m.master_id} · {m.url}</div>
    </button>
  );
};

const Discovery = ({ addr, pairedId, pickedId, onPick }) => {
  const { t } = useI18n();
  const [masters, setMasters] = useState([]);
  const [busy, setBusy] = useState(false);
  const [prefix, setPrefix] = useState(guessPrefix(addr));
  const [port, setPort] = useState("8001");
  const [progress, setProgress] = useState(null);
  const abort = useRef(null);

  const refresh = useCallback(async () => {
    setBusy(true);
    const sources = [...new Set([window.location.origin, BACKEND, norm(addr)])];
    const lists = await Promise.all(sources.map((s) => fetchMasters(s)));
    setMasters((prev) => mergeMasters([...lists.flat(), ...prev.filter((p) => p.scanned)]));
    setBusy(false);
  }, [addr]);

  useEffect(() => { refresh(); }, []); // eslint-disable-line react-hooks/exhaustive-deps

  const scan = async () => {
    abort.current?.abort();
    abort.current = new AbortController();
    setProgress(0);
    await scanSubnet(prefix, port, (m) => setMasters((prev) => mergeMasters([...prev, { ...m, scanned: true }])), setProgress, abort.current.signal);
    setProgress(null);
  };

  return (
    <div className="space-y-3" data-testid="client-discovery-section">
      <div className="flex items-center gap-2">
        <Radar className="w-5 h-5 text-[#FF5E1A]" />
        <span className="tt-eyebrow flex-1">{t("foundMasters")}</span>
        <button data-testid="client-discovery-refresh-button" className="tt-btn tt-btn-light tt-btn-sm" onClick={refresh} disabled={busy}>
          {busy ? <Loader2 className="w-4 h-4 animate-spin" /> : <RefreshCw className="w-4 h-4" />} {t("search")}
        </button>
      </div>
      {masters.length === 0 && !busy && <div className="text-sm text-[#5A6E85]" data-testid="client-discovery-empty">{t("noMastersFound")}</div>}
      <div className="space-y-2">
        {masters.map((m) => <MasterCard key={`${m.master_id}|${m.url}`} m={m} paired={m.master_id === pairedId} selected={m.master_id === pickedId} onPick={onPick} />)}
      </div>
      <details className="rounded-xl bg-[#F4F6F9] p-3">
        <summary className="text-sm font-semibold cursor-pointer">{t("scanNetwork")}</summary>
        <div className="flex flex-wrap gap-2 mt-3 items-center">
          <input data-testid="client-scan-prefix-input" className="tt-input !w-40 font-mono" value={prefix} onChange={(e) => setPrefix(e.target.value)} />
          <span className="font-mono">.1-254 :</span>
          <input data-testid="client-scan-port-input" className="tt-input !w-24 font-mono" value={port} onChange={(e) => setPort(e.target.value)} />
          <button data-testid="client-scan-button" className="tt-btn tt-btn-navy tt-btn-sm" onClick={scan} disabled={progress !== null}>
            {progress !== null ? `${progress}%` : t("scan")}
          </button>
        </div>
        <p className="text-xs text-[#5A6E85] mt-2">{t("scanNote")}</p>
        {window.location.protocol === "https:" && <p className="text-xs text-[#E64C09] font-semibold mt-1" data-testid="client-scan-https-warning">{t("httpsScan")}</p>}
      </details>
    </div>
  );
};

export default function ClientSetup() {
  const { t } = useI18n();
  const nav = useNavigate();
  const saved = loadClient();
  const [name, setName] = useState(saved.name || "");
  const [addr, setAddr] = useState(saved.master_url || BACKEND);
  const [test, setTest] = useState(null);
  const [busy, setBusy] = useState(false);
  const [pairedId, setPairedId] = useState(saved.master_id || null);

  const runTest = async () => {
    setBusy(true);
    try {
      const { data } = await axios.get(`${norm(addr)}/api/info`, { timeout: 4000 });
      setTest({ ok: data.app === "talmtijd", info: data });
    } catch {
      setTest({ ok: false });
    }
    setBusy(false);
  };

  const pick = (m) => {
    setAddr(m.url);
    setTest({ ok: true, info: m });
  };

  const unpair = () => {
    saveClient({ ...loadClient(), master_id: null });
    setPairedId(null);
  };

  const save = async () => {
    const url = norm(addr);
    const chosenId = test?.ok ? test.info.master_id : null;
    const masterId = chosenId || (saved.master_url === url ? pairedId : null);
    saveClient({ ...loadClient(), name: name.trim(), master_url: url, master_id: masterId });
    localStorage.setItem(ROLE_KEY, "client");
    // Only switch this device's local server to client role if it is not the Master we pair with
    axios.get(`${window.location.origin}/api/info`, { timeout: 1500 })
      .then(({ data }) => data.master_id !== masterId && url !== window.location.origin && axios.post(`${window.location.origin}/api/device/role`, { role: "client" }, { timeout: 1500 }))
      .catch(() => {});
    nav("/display");
  };

  const mismatch = test?.ok && pairedId && test.info.master_id !== pairedId;

  return (
    <div className="min-h-screen bg-[#F4F6F9] pb-16" data-testid="client-setup-page">
      <header className="flex items-center justify-between px-6 sm:px-12 py-6">
        <button onClick={() => nav("/?choose=1")} data-testid="client-setup-back-button"><Logo className="h-12" /></button>
        <LangToggle />
      </header>
      <main className="px-6 sm:px-12 max-w-5xl tt-fade">
        <div className="tt-eyebrow">{t("client")}</div>
        <h1 className="tt-h1 text-4xl sm:text-5xl mt-2">{t("clientSetup")}</h1>
        <div className="tt-rule mt-6 mb-8" />
        <div className="grid lg:grid-cols-2 gap-6 items-start">
          <div className="tt-card p-6 sm:p-8 space-y-6">
            <label className="block">
              <span className="tt-eyebrow">{t("name")}</span>
              <input data-testid="client-name-input" className="tt-input mt-2" value={name} placeholder="Scherm Verspringen 1" onChange={(e) => setName(e.target.value)} />
            </label>
            <label className="block">
              <span className="tt-eyebrow">{t("masterAddress")}</span>
              <input data-testid="client-master-address-input" className="tt-input mt-2 font-mono" value={addr} placeholder="http://192.168.1.10:8001" onChange={(e) => { setAddr(e.target.value); setTest(null); }} />
            </label>
            {pairedId && (
              <div className="flex items-center gap-2 text-sm" data-testid="client-paired-info">
                <Link2 className="w-4 h-4 text-green-700" />
                <span className="flex-1">{t("pairedWith")} <b className="font-mono">{pairedId}</b></span>
                <button data-testid="client-unpair-button" className="tt-btn tt-btn-light tt-btn-sm" onClick={unpair}><Unlink className="w-4 h-4" />{t("unpair")}</button>
              </div>
            )}
            {test && (
              <div data-testid="client-connection-result" className={`flex items-center gap-3 rounded-xl p-4 ${test.ok ? "bg-green-50 text-green-800" : "bg-red-50 text-red-700"}`}>
                {test.ok ? <CheckCircle2 className="w-5 h-5" /> : <XCircle className="w-5 h-5" />}
                <span className="font-semibold">
                  {test.ok ? `${t("connOk")} ${test.info.master_name} · ${test.info.event_name} (${test.info.master_id})` : t("connFail")}
                </span>
              </div>
            )}
            {mismatch && <div className="text-sm text-[#E64C09] font-semibold" data-testid="client-repair-warning">{t("repairWarning")}</div>}
            <div className="flex flex-wrap gap-3">
              <button data-testid="client-test-connection-button" className="tt-btn tt-btn-light" onClick={runTest} disabled={busy}>
                {busy && <Loader2 className="w-4 h-4 animate-spin" />} {t("testConn")}
              </button>
              <button data-testid="client-save-start-button" className="tt-btn tt-btn-orange" onClick={save}>{t("saveStart")}</button>
            </div>
          </div>
          <div className="tt-card p-6 sm:p-8">
            <Discovery addr={addr} pairedId={pairedId} pickedId={test?.ok ? test.info.master_id : null} onPick={pick} />
          </div>
        </div>
      </main>
    </div>
  );
}
