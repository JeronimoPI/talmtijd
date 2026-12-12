import { useState } from "react";
import { useNavigate } from "react-router-dom";
import axios from "axios";
import { CheckCircle2, Loader2, XCircle } from "lucide-react";
import { LangToggle, Logo } from "../components/Brand";
import { useI18n } from "../lib/i18n";
import { BACKEND, ROLE_KEY, loadClient, saveClient } from "../lib/api";

export default function ClientSetup() {
  const { t } = useI18n();
  const nav = useNavigate();
  const saved = loadClient();
  const [name, setName] = useState(saved.name || "");
  const [addr, setAddr] = useState(saved.master_url || BACKEND);
  const [test, setTest] = useState(null);
  const [busy, setBusy] = useState(false);

  const norm = (a) => {
    const v = a.trim().replace(/\/$/, "");
    return /^https?:\/\//.test(v) ? v : `http://${v}`;
  };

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

  const save = () => {
    const url = norm(addr);
    const keepPair = saved.master_url === url ? saved.master_id : test?.info?.master_id;
    saveClient({ ...saved, name: name.trim(), master_url: url, master_id: keepPair || null });
    localStorage.setItem(ROLE_KEY, "client");
    nav("/display");
  };

  return (
    <div className="min-h-screen bg-[#F4F6F9]" data-testid="client-setup-page">
      <header className="flex items-center justify-between px-6 sm:px-12 py-6">
        <button onClick={() => nav("/?choose=1")} data-testid="client-setup-back-button"><Logo className="h-12" /></button>
        <LangToggle />
      </header>
      <main className="px-6 sm:px-12 max-w-2xl tt-fade">
        <div className="tt-eyebrow">{t("client")}</div>
        <h1 className="tt-h1 text-4xl sm:text-5xl mt-2">{t("clientSetup")}</h1>
        <div className="tt-rule mt-6 mb-8" />
        <div className="tt-card p-6 sm:p-8 space-y-6">
          <label className="block">
            <span className="tt-eyebrow">{t("name")}</span>
            <input data-testid="client-name-input" className="tt-input mt-2" value={name} placeholder="Scherm Verspringen 1" onChange={(e) => setName(e.target.value)} />
          </label>
          <label className="block">
            <span className="tt-eyebrow">{t("masterAddress")}</span>
            <input data-testid="client-master-address-input" className="tt-input mt-2 font-mono" value={addr} placeholder="http://192.168.1.10:8001" onChange={(e) => { setAddr(e.target.value); setTest(null); }} />
          </label>
          <button disabled className="text-xs text-[#5A6E85] underline-offset-4" data-testid="client-autofind-button">{t("autoFind")}</button>
          {test && (
            <div data-testid="client-connection-result" className={`flex items-center gap-3 rounded-xl p-4 ${test.ok ? "bg-green-50 text-green-800" : "bg-red-50 text-red-700"}`}>
              {test.ok ? <CheckCircle2 className="w-5 h-5" /> : <XCircle className="w-5 h-5" />}
              <span className="font-semibold">
                {test.ok ? `${t("connOk")} ${test.info.master_name} · ${test.info.event_name} (${test.info.master_id})` : t("connFail")}
              </span>
            </div>
          )}
          <div className="flex flex-wrap gap-3">
            <button data-testid="client-test-connection-button" className="tt-btn tt-btn-light" onClick={runTest} disabled={busy}>
              {busy && <Loader2 className="w-4 h-4 animate-spin" />} {t("testConn")}
            </button>
            <button data-testid="client-save-start-button" className="tt-btn tt-btn-orange" onClick={save}>{t("saveStart")}</button>
          </div>
        </div>
      </main>
    </div>
  );
}
