import React from "react";
import ReactDOM from "react-dom/client";
import { QueryClientProvider } from "@tanstack/react-query";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { AppShell } from "./components/AppShell";
import { queryClient } from "./app/query";
import { bootstrapApi } from "./lib/api";
import { DashboardPage } from "./pages/DashboardPage";
import { MatchesPage } from "./pages/MatchesPage";
import { PlaceholderPage } from "./pages/PlaceholderPage";
import { MatchPage } from "./pages/MatchPage";
import { DashboardModulePage } from "./pages/DashboardModulePage";
import "./styles/index.css";

function Bootstrap() {
  const [ready, setReady] = React.useState(false);
  const [failure, setFailure] = React.useState<string | null>(null);
  React.useEffect(() => {
    let alive = true;
    bootstrapApi().then(() => { if (alive) setReady(true); }).catch((error: unknown) => {
      if (alive) setFailure(error instanceof Error ? error.message : "Local API is unavailable");
    });
    return () => { alive = false; };
  }, []);
  if (failure) return <main className="boot-screen"><div className="boot-card"><div className="brand"><span className="brand-mark">A</span><span>aim<span className="brand-muted">audit</span></span></div><h1>Local API unavailable</h1><p>{failure}</p><p>Start the FastAPI development server on 127.0.0.1:8765, then reload this page.</p></div></main>;
  if (!ready) return <main className="boot-screen"><div className="boot-card"><div className="brand"><span className="brand-mark">A</span><span>aim<span className="brand-muted">audit</span></span></div><p>Connecting to local analysis service…</p></div></main>;
  return <QueryClientProvider client={queryClient}><BrowserRouter><Routes><Route element={<AppShell />}><Route index element={<DashboardPage />} /><Route path="matches" element={<MatchesPage />} /><Route path="match/:demoId/:tab?" element={<MatchPage />} /><Route path="settings" element={<PlaceholderPage />} /><Route path="aim" element={<DashboardModulePage module="aim" />} /><Route path="duels" element={<DashboardModulePage module="duels" />} /><Route path="utility" element={<DashboardModulePage module="utility" />} /><Route path="impact" element={<DashboardModulePage module="impact" />} /><Route path="maps" element={<DashboardModulePage module="maps" />} /><Route path="progress" element={<DashboardModulePage module="progress" />} /><Route path="*" element={<Navigate to="/" replace />} /></Route></Routes></BrowserRouter></QueryClientProvider>;
}

ReactDOM.createRoot(document.getElementById("root")!).render(<React.StrictMode><Bootstrap /></React.StrictMode>);
