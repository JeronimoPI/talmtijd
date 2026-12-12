import "@/App.css";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { Toaster } from "sonner";
import { I18nProvider } from "./lib/i18n";
import Setup from "./pages/Setup";
import ClientSetup from "./pages/ClientSetup";
import Login from "./pages/Login";
import Display from "./pages/Display";
import MasterLayout from "./pages/master/MasterLayout";
import Control from "./pages/master/Control";
import Displays from "./pages/master/Displays";
import Profiles from "./pages/master/Profiles";
import StreamDeck from "./pages/master/StreamDeck";
import Settings from "./pages/master/Settings";
import Diagnostics from "./pages/master/Diagnostics";

function App() {
  return (
    <I18nProvider>
      <BrowserRouter>
        <Routes>
          <Route path="/" element={<Setup />} />
          <Route path="/client-setup" element={<ClientSetup />} />
          <Route path="/login" element={<Login />} />
          <Route path="/display" element={<Display />} />
          <Route path="/master" element={<MasterLayout />}>
            <Route index element={<Control />} />
            <Route path="displays" element={<Displays />} />
            <Route path="profiles" element={<Profiles />} />
            <Route path="streamdeck" element={<StreamDeck />} />
            <Route path="settings" element={<Settings />} />
            <Route path="diagnostics" element={<Diagnostics />} />
          </Route>
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </BrowserRouter>
      <Toaster position="top-center" richColors />
    </I18nProvider>
  );
}

export default App;
