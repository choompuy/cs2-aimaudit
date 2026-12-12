import { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "../lib/api";
import { PageHeader } from "../components/PageHeader";
import { JobProgress } from "../components/JobProgress";

type SettingsData = {
  accounts: { steam_id64: string; replays_dir: string };
  storage: { data: string; fallback: boolean; demos: number; linked_count: number; linked: number; parsed: number; unpacked: number; radars: number; icons: number };
  offline: boolean;
  analysis_defaults: { thr: number; window_s: number; safe_dist: number; strict_dist: number };
};
type ImportStatus = { helper_installed: boolean; helper_version: string; replays_dirs: string[]; steam_id64_configured: boolean; share_code_import_available: boolean };

export function SettingsPage() {
  const client = useQueryClient();
  const query = useQuery({ queryKey: ["settings"], queryFn: () => api<SettingsData>("/api/settings") });
  const importStatus = useQuery({ queryKey: ["import-status"], queryFn: () => api<ImportStatus>("/api/import/status") });
  const [helperJob, setHelperJob] = useState<string | null>(null);
  const installHelper = useMutation({
    mutationFn: () => api<{ job_id: string }>("/api/import/helper/install", { method: "POST" }),
    onSuccess: (result) => setHelperJob(result.job_id),
  });
  const [steamId, setSteamId] = useState("");
  const [replaysDir, setReplaysDir] = useState("");
  useEffect(() => {
    if (query.data) {
      setSteamId(query.data.accounts.steam_id64);
      setReplaysDir(query.data.accounts.replays_dir);
    }
  }, [query.data?.accounts.steam_id64, query.data?.accounts.replays_dir]);

  const save = useMutation({
    mutationFn: () => api("/api/settings/accounts", { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ steam_id64: steamId.trim(), replays_dir: replaysDir.trim() }) }),
    onSuccess: () => client.invalidateQueries({ queryKey: ["settings"] }),
  });
  const clearCache = useMutation({
    mutationFn: () => api<{ freed_bytes: number }>("/api/settings/cache/clear", { method: "POST" }),
    onSuccess: () => { client.invalidateQueries({ queryKey: ["settings"] }); client.invalidateQueries({ queryKey: ["dashboard"] }); client.invalidateQueries({ queryKey: ["library"] }); },
  });
  const clearIcons = useMutation({
    mutationFn: () => api<{ freed_bytes: number }>("/api/settings/icons/clear", { method: "POST" }),
    onSuccess: () => client.invalidateQueries({ queryKey: ["settings"] }),
  });

  return <>
    <PageHeader title="Settings" description="Local account, storage and analysis configuration" />
    {query.isLoading && <div className="state-panel">Loading settings…</div>}
    {query.error && <div className="state-panel state-error">{query.error.message}</div>}
    {query.data && <>
      <section className="settings-section">
        <div className="section-heading"><h2>Steam account</h2><span>Stored locally</span></div>
        <div className="settings-form">
          <label>SteamID64<input inputMode="numeric" maxLength={17} value={steamId} onChange={(event) => setSteamId(event.target.value.replace(/\D/g, ""))} placeholder="7656119…" /></label>
          <label>CS2 replays folder<input value={replaysDir} onChange={(event) => setReplaysDir(event.target.value)} placeholder="Leave empty to use the Steam default" /></label>
          <div className="settings-actions"><button className="primary-action" disabled={save.isPending || steamId.length > 0 && steamId.length !== 17} onClick={() => save.mutate()}>{save.isPending ? "Saving…" : "Save account settings"}</button>{save.isSuccess && <span className="success-text">Saved</span>}{save.error && <span className="error-text">{save.error.message}</span>}</div>
        </div>
      </section>
      <section className="settings-section">
        <div className="section-heading"><h2>Analysis defaults</h2><span>Current legacy defaults</span></div>
        <div className="settings-defaults"><SettingValue label="Movement threshold" value={`${query.data.analysis_defaults.thr} u/s`} /><SettingValue label="Duel window" value={`${query.data.analysis_defaults.window_s.toFixed(1)} s`} /><SettingValue label="Safe distance" value={`${query.data.analysis_defaults.safe_dist} units`} /><SettingValue label="Strict distance" value={`${query.data.analysis_defaults.strict_dist} units`} /></div>
        <p className="settings-note">These are the current Streamlit defaults. Editing and persisting analysis thresholds in the new client is not enabled yet.</p>
      </section>
      <section className="settings-section">
        <div className="section-heading"><h2>Storage</h2><span>{query.data.storage.fallback ? "Fallback data directory" : "Local data directory"}</span></div>
        <div className="storage-path">{query.data.storage.data}</div>
        <div className="storage-grid">
          <SettingValue label="Demo files" value={formatBytes(query.data.storage.demos)} />
          <SettingValue label="Linked demos" value={`${query.data.storage.linked_count} · ${formatBytes(query.data.storage.linked)}`} />
          <SettingValue label="Parsed cache" value={formatBytes(query.data.storage.parsed)} />
          <SettingValue label="Unpacked demos" value={formatBytes(query.data.storage.unpacked)} />
          <SettingValue label="Radar assets" value={formatBytes(query.data.storage.radars)} />
          <SettingValue label="Weapon icons" value={formatBytes(query.data.storage.icons)} />
        </div>
        <div className="settings-actions">
          <button disabled={clearCache.isPending} onClick={() => { if (window.confirm("Clear parsed and unpacked caches? Your demo files will remain.")) clearCache.mutate(); }}>{clearCache.isPending ? "Clearing…" : "Clear analysis cache"}</button>
          <button disabled={clearIcons.isPending} onClick={() => { if (window.confirm("Delete downloaded icon assets? They can be downloaded again.")) clearIcons.mutate(); }}>{clearIcons.isPending ? "Clearing…" : "Clear icons"}</button>
          {clearCache.isSuccess && <span className="success-text">Freed {formatBytes(clearCache.data.freed_bytes)}</span>}
          {clearIcons.isSuccess && <span className="success-text">Freed {formatBytes(clearIcons.data.freed_bytes)}</span>}
          {(clearCache.error || clearIcons.error) && <span className="error-text">{(clearCache.error ?? clearIcons.error)?.message}</span>}
        </div>
      </section>
      <section className="settings-section">
        <div className="section-heading"><h2>Steam integration</h2><span>{importStatus.data?.helper_installed ? `Helper ${importStatus.data.helper_version} installed` : "Helper not installed"}</span></div>
        <p className="settings-note">The Steam helper communicates with the running Steam client. It is installed only after you request it; no Steam password is collected by AimAudit.</p>
        {importStatus.error && <p className="error-text">{importStatus.error.message}</p>}
        {importStatus.data && !importStatus.data.helper_installed && <button className="primary-action" disabled={installHelper.isPending} onClick={() => installHelper.mutate()}>{installHelper.isPending ? "Starting…" : "Install Steam helper"}</button>}
        {installHelper.error && <p className="error-text">{installHelper.error.message}</p>}
        {helperJob && <JobProgress jobId={helperJob} onFinished={(job) => { client.invalidateQueries({ queryKey: ["import-status"] }); if (job.status === "succeeded") setHelperJob(null); }} />}
        {importStatus.data?.replays_dirs.map((path) => <div className="storage-path" key={path}>{path}</div>)}
      </section>
      <section className="settings-section">
        <div className="section-heading"><h2>Privacy</h2><span>{query.data.offline ? "Offline mode enabled" : "Network available"}</span></div>
        <p className="settings-note">Demo parsing and analysis run locally. Network requests are made only after explicit actions such as Steam match import or downloading a demo.</p>
      </section>
    </>}
  </>;
}

function SettingValue({ label, value }: { label: string; value: string }) { return <div className="setting-value"><span>{label}</span><strong>{value}</strong></div>; }
function formatBytes(value: number): string {
  if (!value) return "0 B";
  const units = ["B", "KB", "MB", "GB", "TB"];
  const power = Math.min(Math.floor(Math.log(value) / Math.log(1024)), units.length - 1);
  return `${(value / 1024 ** power).toFixed(power ? 1 : 0)} ${units[power]}`;
}
