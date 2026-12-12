import "@/App.css";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { Toaster } from "sonner";
import { I18nProvider } from "./lib/i18n";
import Setup from "./pages/Setup";
import Login from "./pages/Login";
import Screen from "./pages/Screen";
import Registry from "./pages/master/Registry";
import Network from "./pages/master/Network";
import Updates from "./pages/master/Updates";
import MasterLayout from "./pages/master/MasterLayout";
import Control from "./pages/master/Control";
import Profiles from "./pages/master/Profiles";
import StreamDeck from "./pages/master/StreamDeck";
import Settings from "./pages/master/Settings";
import Diagnostics from "./pages/master/Diagnostics";

// Former self-pairing display pages now go to the registry-managed /screen page
const ToScreen = () => <Navigate to={`/screen${window.location.search}`} replace />;

function App() {
  return (
    <I18nProvider>
      <BrowserRouter>
        <Routes>
          <Route path="/" element={<Setup />} />
          <Route path="/client-setup" element={<ToScreen />} />
          <Route path="/screen" element={<Screen />} />
          <Route path="/login" element={<Login />} />
          <Route path="/admin" element={<Navigate to="/master" replace />} />
          <Route path="/display" element={<ToScreen />} />
          <Route path="/master" element={<MasterLayout />}>
            <Route index element={<Control />} />
            <Route path="displays" element={<Registry />} />
            <Route path="updates" element={<Updates />} />
            <Route path="profiles" element={<Profiles />} />
            <Route path="streamdeck" element={<StreamDeck />} />
            <Route path="settings" element={<Settings />} />
            <Route path="network" element={<Network />} />
            <Route path="diagnostics" element={<Diagnostics />} />
          </Route>
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </BrowserRouter>
      <Toaster position="bottom-right" richColors duration={3500} />
    </I18nProvider>
  );
}

export default App;
