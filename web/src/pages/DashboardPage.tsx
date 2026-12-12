import { useMemo } from "react";
import { useSearchParams } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { api, type DashboardBundle } from "../lib/api";
import { fmtPct, fmtRatio } from "../lib/fmt";
import { useTranslations } from "../lib/i18n";
import { PageHeader } from "../components/PageHeader";

type MetricId = "rating" | "kd" | "adr" | "kast" | "win_rate";
interface Summary { n: number; rounds: number; cur: Record<string, number | null>; delta: Record<string, number | null>; delta_info: { w: number; mode: string } | null }
interface MapRow { map: string; n: number; kd: number | null; adr: number | null; win_rate: number | null }
interface TrendRow { value: number | null; roll: number | null }
interface DashboardData extends DashboardBundle {
  data?: { scores?: { aim?: number | null; utility?: number | null; impact?: number | null } };
  by_map?: MapRow[];
  trends?: Partial<Record<MetricId, TrendRow[]>>;
  players?: Record<string, string>;
  tabs: { overview?: { summary?: Summary } } & Record<string, unknown>;
}

const metrics: Array<{ id: MetricId; key: string; fallback: string; digits: number; suffix?: string }> = [
  { id: "rating", key: "dash_rating", fallback: "Rating", digits: 2 },
  { id: "kd", key: "m_kd", fallback: "K/D", digits: 2 },
  { id: "adr", key: "col_adr", fallback: "ADR", digits: 0 },
  { id: "kast", key: "dash_kast", fallback: "KAST", digits: 0, suffix: "%" },
  { id: "win_rate", key: "dash_win_rate", fallback: "Win rate", digits: 0, suffix: "%" },
];

export function DashboardPage() {
  const [params, setParams] = useSearchParams();
  const period = params.get("period") ?? "all";
  const selectedPlayer = params.get("player") ?? "";
  const { t } = useTranslations();
  const query = useQuery({
    queryKey: ["dashboard", "bundle", period, selectedPlayer],
    queryFn: () => {
      const query = new URLSearchParams({ period });
      if (selectedPlayer) query.set("player", selectedPlayer);
      return api<DashboardData>(`/api/dashboard/bundle?${query.toString()}`);
    },
  });
  const summary = query.data?.tabs.overview?.summary;
  const players = useMemo(() => Object.entries(query.data?.players ?? {}), [query.data?.players]);
  const updateParam = (key: string, value: string) => {
    const next = new URLSearchParams(params);
    if (value === "all" || value === "") next.delete(key); else next.set(key, value);
    setParams(next, { replace: true });
  };

  return (
    <>
      <PageHeader title={t("dash_title", "Dashboard")} description={t("dash_caption", "Match history and performance overview")} trailing={
        <div className="header-controls">
          <select aria-label="Player" value={selectedPlayer || query.data?.player || ""} onChange={(event) => updateParam("player", event.target.value)}>
            {query.data?.player && !players.some(([id]) => id === query.data?.player) && <option value={query.data.player}>{query.data.player}</option>}
            {players.map(([id, name]) => <option key={id} value={id}>{name}</option>)}
          </select>
          <div className="period-switch" aria-label="Date range">
            {(["7d", "30d", "90d", "all"] as const).map((value) => <button key={value} className={period === value ? "selected" : ""} onClick={() => updateParam("period", value)}>{value === "all" ? t("all_time", "All time") : value}</button>)}
          </div>
        </div>
      } />
      {query.isLoading && <div className="state-panel">{t("loading", "Loading local match data…")}</div>}
      {query.error && <div className="state-panel state-error">{query.error.message}</div>}
      {query.data && !summary && <div className="state-panel">No dashboard aggregates are available yet. Analyze one or more local demos first.</div>}
      {query.data && summary && (
        <>
          {!query.data.player && <div className="state-panel">{t("dash_no_player", "No player selected. Analyze a demo or configure a Steam account to populate the dashboard.")}</div>}
          <section className="metric-grid dashboard-metrics" aria-label="Performance summary">
            {metrics.map((metric) => <MetricTile key={metric.id} id={metric.id} label={t(metric.key, metric.fallback)} value={summary.cur[metric.id]} delta={summary.delta?.[metric.id]} trend={query.data.trends?.[metric.id]} digits={metric.digits} suffix={metric.suffix} />)}
          </section>
          <section className="score-section">
            <div className="section-heading"><h2>{t("dash_scores", "Performance profile")}</h2><span>{summary.n} {t("matches", "matches")} · {summary.rounds} {t("rounds", "rounds")}</span></div>
            <div className="score-grid">
              <Score label={t("nav_shooting", "Aim")} value={query.data.data?.scores?.aim} />
              <Score label={t("nav_utility", "Utility")} value={query.data.data?.scores?.utility} />
              <Score label={t("nav_impact", "Impact")} value={query.data.data?.scores?.impact} />
            </div>
          </section>
          <section className="content-section">
            <div className="section-heading"><h2>{t("dash_maps", "Map performance")}</h2><span>{query.data.by_map?.length ?? 0} {t("maps", "maps")}</span></div>
            <div className="table-wrap">
              <table><thead><tr><th>{t("map", "Map")}</th><th>{t("matches", "Matches")}</th><th>K/D</th><th>ADR</th><th>{t("dash_win_rate", "Win rate")}</th></tr></thead>
                <tbody>{(query.data.by_map ?? []).slice(0, 8).map((row) => <tr key={row.map}><td className="map-cell">{row.map}</td><td>{row.n}</td><td>{fmtRatio(row.kd)}</td><td>{fmtRatio(row.adr, 0)}</td><td>{fmtPct(row.win_rate, 0)}</td></tr>)}</tbody>
              </table>
              {!query.data.by_map?.length && <div className="empty-state">{t("dash_no_maps", "No map data for this period.")}</div>}
            </div>
          </section>
        </>
      )}
    </>
  );
}

function MetricTile({ id, label, value, delta, trend, digits, suffix = "" }: { id: MetricId; label: string; value: number | null | undefined; delta: number | null | undefined; trend?: TrendRow[]; digits: number; suffix?: string }) {
  const format = (n: number | null | undefined) => n == null || !Number.isFinite(n) ? "—" : `${n.toFixed(digits)}${suffix}`;
  const series = (trend ?? []).map((point) => point.value).filter((point): point is number => point != null && Number.isFinite(point));
  const deltaText = delta == null || !Number.isFinite(delta) ? "" : `${delta > 0 ? "+" : ""}${format(delta)}`;
  return <article className="metric-card metric-tile"><div className="metric-top"><span>{label}</span><Sparkline values={series} /></div><strong>{format(value)}</strong><div className="metric-foot"><span className={delta == null ? "" : delta >= 0 ? "delta-positive" : "delta-negative"}>{deltaText}</span><span>{trend?.length ?? 0} matches</span></div></article>;
}

function Sparkline({ values }: { values: number[] }) {
  if (values.length < 2) return <span className="spark-empty" />;
  const min = Math.min(...values), max = Math.max(...values), span = max - min || 1;
  const points = values.map((value, index) => `${(index / (values.length - 1)) * 72},${24 - ((value - min) / span) * 20}`).join(" ");
  return <svg className="sparkline" viewBox="0 0 72 26" aria-hidden="true"><polyline points={points} /></svg>;
}

function Score({ label, value }: { label: string; value: number | null | undefined }) {
  const known = value != null && Number.isFinite(value);
  return <article className="score-card"><span>{label}</span><strong>{known ? Math.round(value) : "—"}</strong><div className="score-track"><i style={{ width: `${known ? Math.max(0, Math.min(100, value)) : 0}%` }} /></div></article>;
}
