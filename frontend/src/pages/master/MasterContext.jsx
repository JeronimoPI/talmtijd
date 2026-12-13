import { createContext, useCallback, useContext, useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { toast } from "sonner";
import { useSyncSocket } from "../../hooks/useSyncSocket";
import { BACKEND, TOKEN_KEY, api, errMsg, wsUrl } from "../../lib/api";

const Ctx = createContext(null);
export const useMaster = () => useContext(Ctx);

export function MasterProvider({ children }) {
  const nav = useNavigate();
  const token = localStorage.getItem(TOKEN_KEY);
  const [state, setState] = useState(null);
  const [displays, setDisplays] = useState([]);
  const [deck, setDeck] = useState(null);
  const [settings, setSettings] = useState(null);
  const [profiles, setProfiles] = useState([]);
  const [live, setLive] = useState(false);

  const onMessage = useCallback((m) => {
    if (m.type === "state") setState(m.state);
    if (m.type === "displays") setDisplays(m.displays);
    if (m.type === "streamdeck") setDeck(m.status);
    // LIVE commands (Stream Deck / remote admin) only switch the window on the Master computer itself
    if (m.type === "local_live" && ["localhost", "127.0.0.1", "::1"].includes(window.location.hostname)) {
      setLive((v) => (m.mode === "toggle" ? !v : m.mode === "enter"));
    }
    if (m.type === "unauthorized") {
      localStorage.removeItem(TOKEN_KEY);
      nav("/login");
    }
  }, [nav]);

  const sock = useSyncSocket({ url: token ? wsUrl(BACKEND, `/api/ws/control?token=${token}`) : null, onMessage });

  const loadSettings = useCallback(async () => setSettings((await api.get("/settings")).data), []);
  const loadProfiles = useCallback(async () => setProfiles((await api.get("/profiles")).data), []);
  const loadDisplays = useCallback(async () => setDisplays((await api.get("/displays")).data), []);

  useEffect(() => {
    if (!token) {
      nav("/login");
      return;
    }
    loadSettings().catch(() => {});
    if (localStorage.getItem("tt_access") !== "operator") loadProfiles().catch(() => {});
  }, [token, nav, loadSettings, loadProfiles]);

  const command = useCallback(async (cmd, seconds) => {
    try {
      const { data } = await api.post("/timer/command", { command: cmd, seconds });
      setState(data);
    } catch (e) {
      toast.error(errMsg(e));
    }
  }, []);

  const value = { state, displays, deck, settings, setSettings, profiles, loadProfiles, loadSettings, loadDisplays, command, sock, live, setLive };
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}
