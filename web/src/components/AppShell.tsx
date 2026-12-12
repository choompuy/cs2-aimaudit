import { Suspense } from "react";
import { NavLink, Outlet } from "react-router-dom";
import { useAppStore } from "../store/app";
import { useTranslations } from "../lib/i18n";

const nav = [
  { to: "/", key: "nav_dashboard", fallback: "Dashboard" },
  { to: "/matches", key: "nav_matches", fallback: "Matches" },
  { to: "/aim", key: "nav_shooting", fallback: "Aim" },
  { to: "/duels", key: "nav_duels", fallback: "Duels" },
  { to: "/utility", key: "nav_utility", fallback: "Utility" },
  { to: "/impact", key: "nav_impact", fallback: "Impact" },
  { to: "/maps", key: "nav_maps", fallback: "Maps" },
  { to: "/progress", key: "nav_progress", fallback: "Progress" },
];

export function AppShell() {
  const language = useAppStore((state) => state.language);
  const setLanguage = useAppStore((state) => state.setLanguage);
  const { t } = useTranslations();

  return (
    <div className="app-frame">
      <aside className="sidebar">
        <div className="brand"><span className="brand-mark">A</span><span>aim<span className="brand-muted">audit</span></span></div>
        <div className="nav-caption">{t("nav_pages", "Pages")}</div>
        <nav className="nav-list" aria-label={t("nav_pages", "Pages")}>
          {nav.map((item) => (
            <NavLink key={item.to} to={item.to} end={item.to === "/"} className={({ isActive }) => `nav-link${isActive ? " active" : ""}`}>
              <span className="nav-indicator" />{t(item.key, item.fallback)}
            </NavLink>
          ))}
        </nav>
        <div className="sidebar-bottom">
          <NavLink to="/settings" className={({ isActive }) => `nav-link${isActive ? " active" : ""}`}>
            <span className="nav-indicator" />{t("nav_settings", "Settings")}
          </NavLink>
          <label className="language-select">
            <span>{t("language", "Language")}</span>
            <select value={language} onChange={(event) => setLanguage(event.target.value as "en" | "ru")}>
              <option value="en">English</option><option value="ru">Русский</option>
            </select>
          </label>
          <div className="build-label">CS2 AimAudit · Local</div>
        </div>
      </aside>
      <main className="main-area"><Suspense fallback={null}><Outlet /></Suspense></main>
    </div>
  );
}
