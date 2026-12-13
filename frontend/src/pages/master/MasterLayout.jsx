import { toast } from "sonner";
import { useCallback, useEffect, useRef } from "react";
import { NavLink, Outlet, useNavigate } from "react-router-dom";
import { Gamepad2, LayoutGrid, LogOut, Monitor, Palette, Network as NetIcon, Settings as Cog, PackageOpen, Tv, Stethoscope, Wifi, WifiOff } from "lucide-react";
import { LangToggle, Logo, SpeedLines } from "../../components/Brand";
import { useI18n } from "../../lib/i18n";
import { TOKEN_KEY, api } from "../../lib/api";
import { MasterProvider, useMaster } from "./MasterContext";
import { LiveView, isLocalScreen } from "./LiveView";

const TABS = [
  ["/master", "tabControl", LayoutGrid, "nav-control-tab", true],
  ["/master/displays", "tabDisplays", Monitor, "nav-displays-tab"],
  ["/master/profiles", "tabProfiles", Palette, "nav-profiles-tab"],
  ["/master/streamdeck", "tabDeck", Gamepad2, "nav-streamdeck-tab"],
  ["/master/settings", "tabSettings", Cog, "nav-settings-tab"],
  ["/master/network", "tabNetwork", NetIcon, "nav-network-tab"],
  ["/master/diagnostics", "tabDiag", Stethoscope, "nav-diagnostics-tab"],
  ["/master/updates", "tabUpdates", PackageOpen, "nav-updates-tab"],
];

const StatusChips = () => {
  const { t } = useI18n();
  const { sock, displays, deck } = useMaster();
  const online = displays.filter((d) => d.online).length;
  const deckOn = deck?.devices?.length > 0;
  return (
    <div className="hidden md:flex items-center gap-2 text-xs font-bold uppercase tracking-[0.15em]">
      <span data-testid="header-connection-status" className={`flex items-center gap-1.5 px-3 py-2 rounded-full ${sock.connected ? "bg-green-50 text-green-700" : "bg-red-50 text-red-700"}`}>
        {sock.connected ? <Wifi className="w-3.5 h-3.5" /> : <WifiOff className="w-3.5 h-3.5" />}
        {sock.connected ? t("connected") : t("disconnected")}
      </span>
      <span data-testid="header-displays-count" className="px-3 py-2 rounded-full bg-[#0B1528]/5">{online}/{displays.length} {t("displaysOnline")}</span>
      <span data-testid="header-streamdeck-status" className={`px-3 py-2 rounded-full ${deckOn ? "bg-[#FF5E1A]/10 text-[#E64C09]" : "bg-[#0B1528]/5 text-[#5A6E85]"}`}>
        {deckOn ? t("deckConnected") : t("deckNone")}
      </span>
    </div>
  );
};

const Header = () => {
  const { t } = useI18n();
  const nav = useNavigate();
  const { settings } = useMaster();
  const logout = async () => {
    await api.post("/auth/logout").catch(() => {});
    localStorage.removeItem(TOKEN_KEY);
    nav("/login");
  };
  return (
    <header className="bg-white border-b border-[#E2E8F0] relative overflow-hidden">
      <SpeedLines className="absolute right-0 top-0 w-[38rem] h-full opacity-25" />
      <div className="relative flex items-center gap-4 px-4 sm:px-8 py-3">
        <Logo className="h-11" />
        <div className="hidden sm:block border-l-2 border-[#FF5E1A] pl-4">
          <div className="tt-h1 text-xl leading-none">Talmtijd</div>
          <div className="tt-eyebrow mt-1" data-testid="header-master-name">{settings ? `${settings.master_name} · ${settings.event_name}` : "…"}</div>
        </div>
        <div className="flex-1" />
        <StatusChips />
        <LiveButton />
        <LangToggle />
        <button data-testid="logout-button" onClick={logout} className="tt-btn tt-btn-light tt-btn-sm" title={t("logout")}><LogOut className="w-4 h-4" /></button>
      </div>
      <nav className="relative flex gap-1 px-2 sm:px-6 overflow-x-auto tt-scroll">
        {TABS.filter((tab) => localStorage.getItem("tt_access") !== "operator" || tab[0] === "/master").map(([to, key, Icon, tid, end]) => (
          <NavLink
            key={to} to={to} end={end} data-testid={tid}
            className={({ isActive }) => `flex items-center gap-2 px-4 py-3 text-sm font-bold uppercase tracking-[0.12em] border-b-[3px] whitespace-nowrap transition-colors ${isActive ? "border-[#FF5E1A] text-[#0B1528]" : "border-transparent text-[#5A6E85] hover:text-[#0B1528]"}`}
          >
            <Icon className="w-4 h-4" /> {t(key)}
          </NavLink>
        ))}
      </nav>
    </header>
  );
};

const LiveButton = () => {
  const { t } = useI18n();
  const { setLive } = useMaster();
  const remote = !isLocalScreen();
  const go = () => (remote
    ? api.post("/local-display/live", { mode: "on" }).then(() => toast.success(t("liveRemoteSent"))).catch(() => toast.error(t("liveRemoteFail")))
    : setLive(true));
  return (
    <button data-testid="live-button" onClick={go} title={remote ? t("liveRemoteHint") : t("liveHint")}
      className="tt-btn tt-btn-orange tt-btn-sm !px-4 font-black tracking-[0.2em]"><Tv className="w-4 h-4" />LIVE</button>
  );
};

const Console = () => {
  const { live, setLive, settings } = useMaster();
  const started = useRef(false);
  useEffect(() => {  // optional: start in LIVE on the Master computer (explicitly enabled in Settings)
    if (!started.current && settings && isLocalScreen()) {
      started.current = true;
      if (settings.live_autostart) setLive(true);
    }
  }, [settings, setLive]);
  const exit = useCallback(() => setLive(false), [setLive]);
  return (
    <>
      <div className="min-h-screen bg-[#F4F6F9]" data-testid="master-console" style={live ? { display: "none" } : undefined}>
        <Header />
        <main className="px-4 sm:px-8 py-6 max-w-[1600px] mx-auto">
          <Outlet />
        </main>
      </div>
      {live && <LiveView onExit={exit} />}
    </>
  );
};

export default function MasterLayout() {
  return (
    <MasterProvider>
      <Console />
    </MasterProvider>
  );
}
