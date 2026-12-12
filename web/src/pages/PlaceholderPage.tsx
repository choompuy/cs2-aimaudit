import { useLocation } from "react-router-dom";
import { PageHeader } from "../components/PageHeader";

const titles: Record<string, string> = {
  aim: "Aim", duels: "Duels", utility: "Utility", impact: "Impact", maps: "Maps", progress: "Progress", settings: "Settings",
};

export function PlaceholderPage() {
  const location = useLocation();
  const key = location.pathname.replace(/^\//, "") || "dashboard";
  const title = titles[key] ?? "AimAudit";
  return <><PageHeader title={title} description="This module is being migrated. The Streamlit version remains available." /><div className="state-panel">The API and frontend shell are in place. This page will be enabled when its data and interaction parity slice is complete.</div></>;
}
