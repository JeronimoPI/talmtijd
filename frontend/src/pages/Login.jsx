import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { Delete } from "lucide-react";
import { LangToggle, Logo, SpeedLines } from "../components/Brand";
import { useI18n } from "../lib/i18n";
import { ROLE_KEY, TOKEN_KEY, api } from "../lib/api";

export default function Login() {
  const { t } = useI18n();
  const nav = useNavigate();
  const [pin, setPin] = useState("");
  const [error, setError] = useState(false);

  const submit = async (value = pin) => {
    try {
      const { data } = await api.post("/auth/login", { pin: value });
      localStorage.setItem(TOKEN_KEY, data.token);
      localStorage.setItem(ROLE_KEY, "master");
      localStorage.setItem("tt_access", data.role || "admin");
      if (data.role === "admin") api.post("/device/role", { role: "master" }).catch(() => {});
      nav("/master");
    } catch (e) {
      setError(e?.response?.status === 429 ? "tooMany" : "wrongPin");
      setPin("");
    }
  };

  const press = (d) => { setError(false); setPin((p) => (p.length < 12 ? p + d : p)); };

  useEffect(() => {
    const onKey = (e) => {
      if (/^\d$/.test(e.key) && document.activeElement?.tagName !== "INPUT") press(e.key);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  return (
    <div className="min-h-screen bg-[#0B1528] text-white flex flex-col relative overflow-hidden" data-testid="login-page">
      <SpeedLines className="absolute right-0 top-24 w-[60vw] h-64 opacity-40" />
      <header className="flex items-center justify-between px-6 sm:px-12 py-6 relative">
        <button onClick={() => nav("/?choose=1")} className="bg-white rounded-lg p-2" data-testid="login-back-button"><Logo className="h-10" /></button>
        <LangToggle dark />
      </header>
      <main className="flex-1 flex items-center justify-center px-6 relative">
        <form className="w-full max-w-sm tt-fade" onSubmit={(e) => { e.preventDefault(); submit(); }}>
          <div className="tt-eyebrow !text-white/60">{t("master")}</div>
          <h1 className="tt-h1 text-4xl mt-2">{t("pinTitle")}</h1>
          <input
            data-testid="master-pin-input"
            type="password"
            inputMode="numeric"
            autoComplete="off"
            value={pin}
            onChange={(e) => { setError(false); setPin(e.target.value.replace(/\D/g, "")); }}
            placeholder={t("pinHint")}
            className={`mt-6 w-full h-16 rounded-xl bg-white/10 border-2 text-center text-3xl tracking-[0.5em] font-bold outline-none ${error ? "border-red-500" : "border-white/10 focus:border-[#FF5E1A]"}`}
          />
          <div className="h-6 mt-2 text-sm text-red-400 font-semibold" data-testid="master-pin-error">{error ? t(error) : ""}</div>
          <div className="grid grid-cols-3 gap-3 mt-2">
            {["1", "2", "3", "4", "5", "6", "7", "8", "9"].map((d) => (
              <button type="button" key={d} data-testid={`pin-key-${d}`} onClick={() => press(d)} className="tt-btn bg-white/10 hover:bg-white/20 text-2xl h-16">{d}</button>
            ))}
            <button type="button" data-testid="pin-key-clear" onClick={() => setPin("")} className="tt-btn bg-white/5 text-xs">{t("clear")}</button>
            <button type="button" data-testid="pin-key-0" onClick={() => press("0")} className="tt-btn bg-white/10 hover:bg-white/20 text-2xl">0</button>
            <button type="button" data-testid="pin-key-backspace" onClick={() => setPin((p) => p.slice(0, -1))} className="tt-btn bg-white/5"><Delete className="w-6 h-6" /></button>
          </div>
          <button type="submit" data-testid="master-pin-submit-button" className="tt-btn tt-btn-orange w-full mt-5 text-lg" disabled={pin.length < 4}>{t("login")}</button>
        </form>
      </main>
    </div>
  );
}
