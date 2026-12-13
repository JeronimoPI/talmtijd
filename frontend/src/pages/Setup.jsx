import { useEffect, useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { MonitorPlay, Radio } from "lucide-react";
import { LangToggle, Logo, SpeedLines } from "../components/Brand";
import { useI18n } from "../lib/i18n";
import { ROLE_KEY } from "../lib/api";

const RoleCard = ({ testId, icon: Icon, title, desc, onClick, dark }) => (
  <button
    data-testid={testId}
    onClick={onClick}
    className={`group relative text-left rounded-2xl p-8 min-h-[220px] overflow-hidden border-2 transition-[transform,border-color] duration-200 hover:-translate-y-1 ${
      dark ? "bg-[#0B1528] text-white border-[#0B1528] hover:border-[#FF5E1A]" : "bg-white border-[#E2E8F0] hover:border-[#FF5E1A]"
    }`}
  >
    <Icon className="w-10 h-10 text-[#FF5E1A]" strokeWidth={2.5} />
    <div className="tt-h1 text-3xl mt-6">{title}</div>
    <p className={`mt-3 text-sm leading-relaxed max-w-xs ${dark ? "text-white/70" : "text-[#5A6E85]"}`}>{desc}</p>
    <SpeedLines className="absolute -right-8 bottom-0 w-64 h-20 opacity-60 group-hover:opacity-100 transition-opacity" />
  </button>
);

export default function Setup() {
  const { t } = useI18n();
  const nav = useNavigate();
  const [params] = useSearchParams();
  const [remember, setRemember] = useState(localStorage.getItem("tt_remember_role") === "1");
  const choose = (role) => { localStorage.setItem("tt_remember_role", remember ? "1" : "0"); localStorage.setItem(ROLE_KEY, role); nav(role === "master" ? "/login" : "/screen"); };

  useEffect(() => {
    if (params.get("choose") || localStorage.getItem("tt_remember_role") !== "1") return;  // startup choice unless remembered
    const role = localStorage.getItem(ROLE_KEY);
    if (role === "master") nav("/master", { replace: true });
    if (role === "client") nav("/screen", { replace: true });
  }, [nav, params]);

  return (
    <div className="min-h-screen bg-[#F4F6F9] flex flex-col" data-testid="role-setup-page">
      <header className="flex items-center justify-between px-6 sm:px-12 py-6">
        <Logo className="h-14" />
        <LangToggle />
      </header>
      <main className="flex-1 px-6 sm:px-12 pb-16 max-w-6xl w-full tt-fade">
        <div className="tt-eyebrow">{t("tagline")}</div>
        <h1 className="tt-h1 text-5xl sm:text-6xl lg:text-7xl mt-3 text-[#0B1528]">
          Talm<span className="text-[#FF5E1A]">tijd</span>
        </h1>
        <p className="mt-3 text-base md:text-lg text-[#5A6E85]">{t("product")}</p>
        <div className="tt-rule mt-10 mb-10 max-w-xl" />
        <div className="tt-eyebrow mb-5">{t("chooseRole")}</div>
        <div className="grid md:grid-cols-2 gap-6 max-w-4xl">
          <RoleCard testId="role-select-master-button" icon={Radio} title={t("master")} desc={t("masterDesc")} onClick={() => choose("master")} dark />
          <RoleCard testId="role-select-client-button" icon={MonitorPlay} title={t("client")} desc={t("clientDesc")} onClick={() => choose("client")} />
        </div>
        <label className="flex items-center gap-3 mt-8 text-sm font-bold text-[#0B1528] cursor-pointer w-fit" data-testid="role-remember-label">
          <input data-testid="role-remember-checkbox" type="checkbox" className="w-5 h-5 accent-[#FF5E1A]" checked={remember} onChange={(e) => setRemember(e.target.checked)} />
          {t("rememberRole")}
        </label>
      </main>
    </div>
  );
}
