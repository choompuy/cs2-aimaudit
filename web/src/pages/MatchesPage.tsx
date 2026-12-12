import { useCallback, useState } from "react";
import { Link } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, type LibraryResponse } from "../lib/api";
import { PageHeader } from "../components/PageHeader";
import { JobProgress, type JobData } from "../components/JobProgress";

type ImportStatus = { helper_installed: boolean; helper_version: string; steam_id64_configured: boolean };

export function MatchesPage() {
  const client = useQueryClient();
  const [shareCode, setShareCode] = useState("");
  const [jobId, setJobId] = useState<string | null>(null);
  const library = useQuery({ queryKey: ["library"], queryFn: () => api<LibraryResponse>("/api/library") });
  const importStatus = useQuery({ queryKey: ["import-status"], queryFn: () => api<ImportStatus>("/api/import/status") });
  const refresh = useMutation({
    mutationFn: () => api<{ job_id: string }>("/api/import/refresh", { method: "POST" }),
    onSuccess: (result) => setJobId(result.job_id),
  });
  const share = useMutation({
    mutationFn: (code: string) => api<{ job_id: string }>("/api/import/share-code", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ code }) }),
    onSuccess: (result) => { setJobId(result.job_id); setShareCode(""); },
  });
  const rowAction = useMutation({
    mutationFn: ({ action, matchId }: { action: "download" | "local"; matchId: string }) => api<{ job_id: string }>(`/api/import/${action}/${encodeURIComponent(matchId)}`, { method: "POST" }),
    onSuccess: (result) => setJobId(result.job_id),
  });
  const upload = useMutation({
    mutationFn: (file: File) => api("/api/settings/library/upload?filename=" + encodeURIComponent(file.name), { method: "POST", headers: { "Content-Type": "application/octet-stream" }, body: file }),
    onSuccess: () => { client.invalidateQueries({ queryKey: ["library"] }); client.invalidateQueries({ queryKey: ["dashboard"] }); },
  });
  const remove = useMutation({
    mutationFn: (demoId: string) => api(`/api/library/${encodeURIComponent(demoId)}`, { method: "DELETE" }),
    onSuccess: () => { client.invalidateQueries({ queryKey: ["library"] }); client.invalidateQueries({ queryKey: ["dashboard"] }); },
  });
  const finishJob = useCallback((_job: JobData) => {
    client.invalidateQueries({ queryKey: ["library"] });
    client.invalidateQueries({ queryKey: ["dashboard"] });
    client.invalidateQueries({ queryKey: ["import-status"] });
  }, [client]);
  const helperReady = importStatus.data?.helper_installed ?? false;

  return <>
    <PageHeader title="Matches" description="Steam match history and local demo library" trailing={
      <div className="matches-actions">
        <button disabled={!helperReady || refresh.isPending} onClick={() => refresh.mutate()}>{refresh.isPending ? "Starting…" : "Refresh Steam matches"}</button>
        <label className="upload-control">Import demo<input type="file" accept=".dem,.dem.bz2,.dem.gz,.dem.zst,.bz2,.gz,.zst,.zip" disabled={upload.isPending} onChange={(event) => { const file = event.target.files?.[0]; if (file) upload.mutate(file); event.currentTarget.value = ""; }} /></label>
      </div>
    } />
    {!helperReady && <div className="filter-note">Steam match refresh and share-code import require the local helper. <Link to="/settings">Install it in Settings</Link>.</div>}
    {importStatus.data && !importStatus.data.steam_id64_configured && <div className="filter-note">SteamID64 is not configured. Set it in <Link to="/settings">Settings</Link> to identify your player in match records.</div>}
    {jobId && <JobProgress jobId={jobId} onFinished={finishJob} />}
    {refresh.error && <div className="state-panel state-error">{refresh.error.message}</div>}
    {share.error && <div className="state-panel state-error">{share.error.message}</div>}
    {rowAction.error && <div className="state-panel state-error">{rowAction.error.message}</div>}
    {upload.error && <div className="state-panel state-error">{upload.error.message}</div>}
    {remove.error && <div className="state-panel state-error">{remove.error.message}</div>}
    <section className="share-code-panel">
      <div><strong>Import by share code</strong><p>Enter a CSGO share code from your match history.</p></div>
      <form onSubmit={(event) => { event.preventDefault(); if (shareCode.trim()) share.mutate(shareCode.trim()); }}>
        <input value={shareCode} onChange={(event) => setShareCode(event.target.value)} placeholder="CSGO-XXXXX-XXXXX-XXXXX-XXXXX-XXXXX" maxLength={64} />
        <button disabled={!helperReady || share.isPending || shareCode.trim().length < 5}>{share.isPending ? "Adding…" : "Add match"}</button>
      </form>
    </section>
    {library.isLoading && <div className="state-panel">Loading library…</div>}
    {library.error && <div className="state-panel state-error">{library.error.message}</div>}
    {library.data && <section className="table-wrap">
      <div className="table-toolbar"><strong>{library.data.count} matches</strong><span>Local cache · {library.data.signature}</span></div>
      <table><thead><tr><th>Map</th><th>Date</th><th>Score</th><th>Result</th><th>Demo</th><th>Analysis</th><th>Action</th></tr></thead>
        <tbody>{library.data.matches.map((match) => <tr key={match.key}>
          <td className="map-cell">{match.demo_id ? <Link className="match-open" to={`/match/${encodeURIComponent(match.demo_id)}/overview`}>{match.map ?? "Unknown map"}</Link> : (match.map ?? "Unknown map")}</td>
          <td>{match.played_at ? new Date(match.played_at).toLocaleString() : "—"}</td>
          <td>{match.score ? `${match.score[0]} : ${match.score[1]}` : "—"}</td>
          <td><span className={`result-tag ${match.result ?? "unknown"}`}>{match.result ?? "—"}</span></td>
          <td>{match.demo_state}</td><td>{match.has_stats ? "Ready" : "Not analyzed"}</td>
          <td className="table-actions">
            {match.demo_id && <button className="table-action danger" onClick={() => { if (window.confirm(`Remove ${match.map ?? "this demo"} from the library?`)) remove.mutate(match.demo_id!); }}>Remove</button>}
            {!match.demo_id && match.match_id && match.demo_state === "ready" && <button className="table-action" disabled={rowAction.isPending} onClick={() => rowAction.mutate({ action: "download", matchId: match.match_id! })}>Download</button>}
            {!match.demo_id && match.match_id && match.demo_state === "manual" && <button className="table-action" disabled={rowAction.isPending} onClick={() => rowAction.mutate({ action: "local", matchId: match.match_id! })}>Import</button>}
            {!match.demo_id && match.demo_state === "expired" && <span className="table-muted">Expired</span>}
          </td>
        </tr>)}</tbody>
      </table>
      {library.data.matches.length === 0 && <div className="empty-state">No matches in the local library.</div>}
    </section>}
  </>;
}
