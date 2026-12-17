import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter, Route, Routes } from "react-router-dom";
import "./index.css";
import { Layout } from "./components/Layout";
import { PromptCenter } from "./components/PromptCenter";
import { StatusProvider, ToastProvider } from "./lib/store";
import Dashboard from "./pages/Dashboard";
import Jobs from "./pages/Jobs";
import Applications from "./pages/Applications";
import ProfilePage from "./pages/Profile";
import Answers from "./pages/Answers";
import Sources from "./pages/Sources";
import ActivityPage from "./pages/Activity";
import SettingsPage from "./pages/Settings";

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <BrowserRouter>
      <ToastProvider>
        <StatusProvider>
          <Layout>
            <Routes>
              <Route path="/" element={<Dashboard />} />
              <Route path="/vagas" element={<Jobs />} />
              <Route path="/candidaturas" element={<Applications />} />
              <Route path="/perfil" element={<ProfilePage />} />
              <Route path="/respostas" element={<Answers />} />
              <Route path="/fontes" element={<Sources />} />
              <Route path="/atividade" element={<ActivityPage />} />
              <Route path="/configuracoes" element={<SettingsPage />} />
              <Route path="*" element={<Dashboard />} />
            </Routes>
          </Layout>
          <PromptCenter />
        </StatusProvider>
      </ToastProvider>
    </BrowserRouter>
  </StrictMode>,
);
