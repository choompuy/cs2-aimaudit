import { useQuery } from "@tanstack/react-query";
import { api, type LibraryResponse } from "../lib/api";
import { PageHeader } from "../components/PageHeader";
import { Link } from "react-router-dom";

export function MatchesPage() {
  const { data, isLoading, error } = useQuery({
    queryKey: ["library"],
    queryFn: () => api<LibraryResponse>("/api/library"),
  });
  return (
    <>
      <PageHeader title="Matches" description="Local demo library. Opening a match analysis is available in the next vertical slice." />
      {isLoading && <div className="state-panel">Loading library…</div>}
      {error && <div className="state-panel state-error">{error.message}</div>}
      {data && <section className="table-wrap">
        <div className="table-toolbar"><strong>{data.count} matches</strong><span>Local cache · {data.signature}</span></div>
        <table><thead><tr><th>Map</th><th>Date</th><th>Score</th><th>Result</th><th>Demo</th><th>Analysis</th></tr></thead>
          <tbody>{data.matches.map((match) => <tr key={match.key}>
            <td className="map-cell">{match.demo_id ? <Link className="match-open" to={`/match/${encodeURIComponent(match.demo_id)}/overview`}>{match.map ?? "Unknown map"}</Link> : (match.map ?? "Unknown map")}</td>
            <td>{match.played_at ? new Date(match.played_at).toLocaleString() : "—"}</td>
            <td>{match.score ? `${match.score[0]} : ${match.score[1]}` : "—"}</td>
            <td><span className={`result-tag ${match.result ?? "unknown"}`}>{match.result ?? "—"}</span></td>
            <td>{match.demo_state}</td><td>{match.has_stats ? "Ready" : "Not analyzed"}</td>
          </tr>)}</tbody>
        </table>
        {data.matches.length === 0 && <div className="empty-state">No matches in the local library.</div>}
      </section>}
    </>
  );
}
