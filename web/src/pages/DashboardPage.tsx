import { Link, useSearchParams } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { api, type DashboardBundle } from "../lib/api";
import { fmtPct, fmtRatio } from "../lib/fmt";
import { useTranslations } from "../lib/i18n";
import { PageHeader } from "../components/PageHeader";
import { DashboardControls } from "../components/DashboardControls";

type MetricId = "rating" | "kd" | "adr" | "kast" | "win_rate";
interface Summary { n: number; rounds: number; cur: Record<string, number | null>; delta: Record<string, number | null>; delta_info: { w: number; mode: string } | null }
interface TrendRow { value: number | null; roll: number | null }
interface DashboardData extends DashboardBundle {
  data?: Record<string, unknown> & { scores?: { aim?: number | null; utility?: number | null; impact?: number | null } };
  tabs: Record<string, unknown> & { overview?: { summary?: Summary } };
}

const metrics: Array<{ id: MetricId; key: string; fallback: string; digits: number; suffix?: string }> = [
  { id: "rating", key: "dash_rating", fallback: "Rating", digits: 2 },
  { id: "kd", key: "m_kd", fallback: "K/D", digits: 2 },
  { id: "adr", key: "col_adr", fallback: "ADR", digits: 0 },
  { id: "kast", key: "dash_kast", fallback: "KAST", digits: 0, suffix: "%" },
  { id: "win_rate", key: "dash_win_rate", fallback: "Win rate", digits: 0, suffix: "%" },
];

export function DashboardPage() {
  const [params] = useSearchParams();
  const filterKey = params.toString() || "period=all";
  const { t, language } = useTranslations();
  const query = useQuery({
    queryKey: ["dashboard", "bundle", filterKey, language],
    queryFn: () => api<DashboardData>(`/api/dashboard/bundle?${filterKey}&lang=${language}`),
  });
  const summary = query.data?.tabs.overview?.summary;

  return (
    <>
      <PageHeader title={t("dash_title", "Dashboard")} description={t("dash_caption", "Match history and performance overview")} trailing={
        <DashboardControls players={query.data?.players} selectedPlayer={query.data?.player ?? ""} maps={query.data?.filter_options?.maps ?? []} weapons={query.data?.filter_options?.weapons ?? []} classes={query.data?.filter_options?.classes ?? []} />
      } />
      {query.isLoading && <div className="state-panel">{t("loading", "Loading local match data…")}</div>}
      {query.error && <div className="state-panel state-error">{query.error.message}</div>}
      {query.data?.unsupported_filters?.includes("exclude_multi_target") && <div className="filter-note">{t("filter_multi_target_unsupported", "Multi-target duel exclusion is not supported by the current cached duel schema; it has not been applied.")}</div>}
      {query.data && !summary && <div className="state-panel">No dashboard aggregates are available yet. Analyze one or more local demos first.</div>}
      {query.data && summary && (
        <>
          {!query.data.player && <div className="state-panel">{t("dash_no_player", "No player selected. Analyze a demo or configure a Steam account to populate the dashboard.")}</div>}
          <section className="metric-grid dashboard-metrics" aria-label="Performance summary">
            {metrics.map((metric) => <MetricTile key={metric.id} label={t(metric.key, metric.fallback)} value={summary.cur[metric.id]} delta={summary.delta?.[metric.id]} trend={query.data.trends?.[metric.id]} digits={metric.digits} suffix={metric.suffix} />)}
          </section>
          <section className="score-section">
            <div className="section-heading"><h2>{t("dash_scores", "Performance profile")}</h2><span>{summary.n} {t("matches", "matches")} · {summary.rounds} {t("rounds", "rounds")}</span></div>
            <div className="score-grid">
              <Score label={t("nav_shooting", "Aim")} value={query.data.data?.scores?.aim} />
              <Score label={t("nav_utility", "Utility")} value={query.data.data?.scores?.utility} />
              <Score label={t("nav_impact", "Impact")} value={query.data.data?.scores?.impact} />
            </div>
          </section>
          <section className="content-section insight-section">
            <div className="section-heading"><h2>{t("dash_focus_title", "What to train")}</h2></div>
            {query.data.localized?.focus && <article className="focus-card"><div><span>{t("dc_focus_of_week", "Focus of the week")}</span><p>{query.data.localized.focus.text}</p><small>{t("dash_train", "Train:")} {query.data.localized.focus.hint_text}</small></div>{insightPath(query.data.localized.focus.chart, params) && <Link to={insightPath(query.data.localized.focus.chart, params)!}>{t("dash_show_chart", "Open analysis")}</Link>}</article>}
            <div className="insight-grid">{(query.data.localized?.insights ?? []).map((insight, index) => <article className={`insight-card ${insight.low ? "low" : ""}`} key={`${insight.kind}-${index}`}><p>{insight.text}</p>{insight.low ? <small>{insight.low_n_text}</small> : <><small>{insight.sample_n ? `n=${insight.sample_n}` : ""} · {insight.hint_text}</small>{insightPath(insight.chart, params) && <Link to={insightPath(insight.chart, params)!}>{t("dash_show_chart", "Open analysis")}</Link>}</>}</article>)}</div>
            {!query.data.localized?.focus && !query.data.localized?.insights.length && <div className="empty-state">{t("dash_ins_none", "Not enough data for training insights yet.")}</div>}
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

function MetricTile({ label, value, delta, trend, digits, suffix = "" }: { label: string; value: number | null | undefined; delta: number | null | undefined; trend?: TrendRow[]; digits: number; suffix?: string }) {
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

function insightPath(chart?: [string | null, string | null], params?: URLSearchParams): string | null {
  if (!chart?.[0]) return null;
  const tab = chart[0] === "shooting" ? "aim" : chart[0];
  if (!["aim", "duels", "utility", "impact", "maps", "progress"].includes(tab)) return null;
  const search = params?.toString();
  return `/${tab}${search ? `?${search}` : ""}`;
}

function Score({ label, value }: { label: string; value: number | null | undefined }) {
  const known = value != null && Number.isFinite(value);
  return <article className="score-card"><span>{label}</span><strong>{known ? Math.round(value) : "—"}</strong><div className="score-track"><i style={{ width: `${known ? Math.max(0, Math.min(100, value)) : 0}%` }} /></div></article>;
}
