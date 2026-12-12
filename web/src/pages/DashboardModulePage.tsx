import { useMemo } from "react";
import { useSearchParams } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { api } from "../lib/api";
import { fmtPct, fmtRatio } from "../lib/fmt";
import { useTranslations } from "../lib/i18n";
import { PageHeader } from "../components/PageHeader";
import { DashboardControls } from "../components/DashboardControls";

type DataRow = Record<string, unknown>;
interface ModuleBundle {
  player: string | null;
  counts: { matches: number; rounds: number; duels: number };
  data: Record<string, unknown>;
  tabs: Record<string, unknown>;
  trends: Record<string, DataRow[]>;
  by_map: DataRow[];
  by_weapon: DataRow[];
  by_band: DataRow[];
  by_duel_type: DataRow[];
  matches: DataRow[];
  more: Record<string, unknown>;
  players?: Record<string, string>;
  unsupported_filters?: string[];
  filter_options?: { maps: string[]; weapons: string[]; classes: string[] };
}

const config = {
  aim: { title: "Aim", description: "Accuracy, aim error, hit placement and shot discipline." },
  duels: { title: "Duels", description: "Engagement outcomes, first-shot advantage and duel quality." },
  utility: { title: "Utility", description: "Grenade usage, flash impact and utility efficiency." },
  impact: { title: "Impact", description: "Opening duels, trades, clutches and round contribution." },
  maps: { title: "Maps", description: "Performance breakdown by map." },
  progress: { title: "Progress", description: "Match-by-match performance trends and milestones." },
} as const;
type ModuleId = keyof typeof config;

export function DashboardModulePage({ module }: { module: ModuleId }) {
  const [params] = useSearchParams();
  const { t } = useTranslations();
  const filterKey = params.toString() || "period=all";
  const period = params.get("period") ?? "all";
  const query = useQuery({
    queryKey: ["dashboard", "bundle", filterKey],
    queryFn: () => api<ModuleBundle>(`/api/dashboard/bundle?${filterKey}`),
  });
  const current = config[module];
  const title = t(`nav_${module === "aim" ? "shooting" : module}`, current.title);
  const summary = (query.data?.tabs.overview as { summary?: DataRow } | undefined)?.summary;
  const trends = useMemo(() => query.data?.trends ?? {}, [query.data?.trends]);

  return <>
    <PageHeader title={title} description={t(`${module}_caption`, current.description)} trailing={
      <DashboardControls players={query.data?.players} selectedPlayer={query.data?.player ?? ""} maps={query.data?.filter_options?.maps ?? []} weapons={query.data?.filter_options?.weapons ?? []} classes={query.data?.filter_options?.classes ?? []} />
    } />
    {query.isLoading && <div className="state-panel">Loading dashboard data…</div>}
    {query.error && <div className="state-panel state-error">{query.error.message}</div>}
    {query.data?.unsupported_filters?.includes("exclude_multi_target") && <div className="filter-note">Multi-target duel exclusion is not supported by the current cached duel schema; it has not been applied.</div>}
    {query.data && !query.data.player && <div className="state-panel">No player selected. Analyze local demos or configure a Steam account first.</div>}
    {query.data && summary && <>
      <div className="module-context"><span>{query.data.counts.matches} matches</span><span>{query.data.counts.rounds} rounds</span><span>{query.data.counts.duels} duels</span><span>Period: {period}</span></div>
      {module === "aim" && <AimModule data={query.data.data} trends={trends} />}
      {module === "duels" && <DuelsModule data={query.data.data} byBand={query.data.by_band} byType={query.data.by_duel_type} />}
      {module === "utility" && <UtilityModule data={query.data.data} />}
      {module === "impact" && <ImpactModule data={query.data.data} />}
      {module === "maps" && <MapsModule rows={query.data.by_map} />}
      {module === "progress" && <ProgressModule trends={trends} matches={query.data.matches} more={query.data.more} />}
    </>}
    {query.data && !summary && <div className="state-panel">No aggregates are available for the current player and filter selection.</div>}
  </>;
}

function AimModule({ data, trends }: { data: Record<string, unknown>; trends: Record<string, DataRow[]> }) {
  const cond = asObject(data.cond);
  return <>
    <TrendSection trends={trends} metrics={["aim_err", "first_acc", "accuracy", "onhead", "cs_pct"]} />
    <section className="content-section"><SectionTitle title="First-shot advantage" /><RowsTable rows={asRows(cond.by_first)} columns={[["case", "First shooter"], ["n", "Duels"], ["wins", "Wins"], ["wr", "Win rate"]]} /></section>
    <section className="content-section"><SectionTitle title="Aim error breakdown" /><RowsTable rows={asRows(cond.by_err)} columns={[["bin", "Error range"], ["n", "Duels"], ["wins", "Wins"], ["wr", "Win rate"], ["kills_pct", "Kill share"]]} /></section>
    <div className="two-col-blocks">
      <DataBlock title="Lost duel causes" value={data.loss} columns={[["cause", "Cause"], ["n", "Duels"], ["share", "Share"]]} />
      <DataBlock title="Weapon ladder" value={data.ladder} columns={[["weapon", "Weapon"], ["shots", "Shots"], ["hits", "Hits"], ["accuracy", "Accuracy"], ["kd", "K/D"]]} />
      <DataBlock title="Hit placement" value={data.hitgroups} columns={[["hitgroup", "Hitgroup"], ["hits", "Hits"], ["share", "Share"]]} />
      <DataBlock title="Speed accuracy" value={data.speed_acc} columns={[["band", "Movement"], ["shots", "Shots"], ["accuracy", "Accuracy"]]} />
    </div>
    <ObjectMetrics title="Risk model validation" value={asObject(data.risky_val)} />
    <ObjectMetrics title="Aim bias" value={asObject(data.bias)} />
  </>;
}

function DuelsModule({ data, byBand, byType }: { data: Record<string, unknown>; byBand: DataRow[]; byType: DataRow[] }) {
  const cond = asObject(data.cond);
  return <>
    <section className="content-section"><SectionTitle title="Distance bands" /><RowsTable rows={byBand} columns={[["band", "Distance"], ["duels", "Duels"], ["kd", "K/D"], ["hs_pct", "Headshots"], ["open_win_pct", "Opening win rate"], ["err_med", "Median error"], ["dur_med", "Median duration"]]} /></section>
    <section className="content-section"><SectionTitle title="Duel types" /><RowsTable rows={byType} columns={[["type", "Type"], ["duels", "Duels"], ["kd", "K/D"], ["hs_pct", "Headshots"], ["open_win_pct", "Opening win rate"], ["traded", "Trades"]]} /></section>
    <div className="two-col-blocks">
      <DataBlock title="Lost duel causes" value={data.loss} columns={[["cause", "Cause"], ["n", "Duels"], ["share", "Share"]]} />
      <DataBlock title="Trade funnel" value={data.funnel} />
      <DataBlock title="Win rate by first shot" value={cond.by_first} columns={[["case", "First shooter"], ["n", "Duels"], ["wins", "Wins"], ["wr", "Win rate"]]} />
    </div>
  </>;
}

function UtilityModule({ data }: { data: Record<string, unknown> }) {
  const util = asObject(data.util);
  const rows = ["thrown", "flash", "smoke", "he", "molotov", "decoy", "enemies_flashed", "enemy_blind_s", "team_flashed", "flash_assists", "util_dmg", "team_util_dmg", "unused_value"]
    .filter((key) => util[key] !== undefined).map((key) => ({ metric: key, value: util[key] }));
  return <>
    <section className="content-section"><SectionTitle title="Utility totals" /><RowsTable rows={rows} columns={[["metric", "Metric"], ["value", "Value"]]} /></section>
    <div className="two-col-blocks">
      <DataBlock title="Utility quality" value={data.util} />
      <DataBlock title="Isolation at death" value={data.iso} />
    </div>
  </>;
}

function ImpactModule({ data }: { data: Record<string, unknown> }) {
  return <>
    <ObjectMetrics title="Composite scores" value={asObject(data.scores)} />
    <div className="two-col-blocks">
      <DataBlock title="KAST components" value={data.kast} />
      <DataBlock title="Trade funnel" value={data.funnel} />
      <DataBlock title="Isolation" value={data.iso} />
      <DataBlock title="Event timing" value={data.timing} />
    </div>
  </>;
}

function MapsModule({ rows }: { rows: DataRow[] }) {
  return <section className="content-section"><SectionTitle title="Map performance" /><RowsTable rows={rows} columns={[["map", "Map"], ["n", "Matches"], ["kd", "K/D"], ["adr", "ADR"], ["hs_pct", "HS %"], ["accuracy", "Accuracy"], ["open_win_pct", "Opening win rate"], ["win_rate", "Win rate"], ["rating", "Rating"], ["kast", "KAST"]]} /></section>;
}

function ProgressModule({ trends, matches, more }: { trends: Record<string, DataRow[]>; matches: DataRow[]; more: Record<string, unknown> }) {
  return <>
    <TrendSection trends={trends} metrics={["rating", "kd", "adr", "kast", "win_rate"]} />
    <div className="two-col-blocks">
      <DataBlock title="Recent records" value={more.records} />
      <DataBlock title="Form" value={more.form} />
      <DataBlock title="Multikills" value={more.multikills} />
      <DataBlock title="Clutches" value={more.clutches} />
    </div>
    <section className="content-section"><SectionTitle title="Match history" /><RowsTable rows={matches} columns={[["played_at", "Date"], ["map", "Map"], ["result", "Result"], ["score", "Score"], ["rounds", "Rounds"], ["kills", "Kills"], ["deaths", "Deaths"], ["kd", "K/D"], ["adr", "ADR"], ["rating", "Rating"]]} /></section>
  </>;
}

function TrendSection({ trends, metrics }: { trends: Record<string, DataRow[]>; metrics: string[] }) {
  return <section className="trend-grid">{metrics.map((metric) => <TrendCard key={metric} metric={metric} rows={trends[metric] ?? []} />)}</section>;
}

function TrendCard({ metric, rows }: { metric: string; rows: DataRow[] }) {
  const values = rows.map((row) => finite(row.value)).filter((value): value is number => value !== null);
  const points = values.map((value, index) => {
    const min = Math.min(...values), max = Math.max(...values), span = max - min || 1;
    return `${(index / Math.max(values.length - 1, 1)) * 260},${74 - ((value - min) / span) * 64}`;
  }).join(" ");
  const last = values.at(-1);
  return <article className="trend-card"><div><span>{metricLabel(metric)}</span><strong>{last === undefined ? "—" : fmtMetric(metric, last)}</strong></div>{values.length > 1 ? <svg viewBox="0 0 260 80" preserveAspectRatio="none"><polyline points={points} /></svg> : <div className="trend-empty">Not enough samples</div>}<small>{rows.length} matches</small></article>;
}

function DataBlock({ title, value, columns }: { title: string; value: unknown; columns?: Array<[string, string]> }) {
  if (Array.isArray(value)) return <section className="content-section"><SectionTitle title={title} /><RowsTable rows={asRows(value)} columns={columns} /></section>;
  return <section className="content-section"><SectionTitle title={title} /><ObjectMetrics title={title} value={asObject(value)} /></section>;
}

function ObjectMetrics({ title, value }: { title: string; value: DataRow }) {
  const entries = Object.entries(value).filter(([, item]) => item == null || ["string", "number", "boolean"].includes(typeof item));
  if (!entries.length) return <div className="empty-state">{title}: no data available.</div>;
  return <section className="content-section"><SectionTitle title={title} /><div className="object-metrics">{entries.slice(0, 16).map(([key, item]) => <div key={key}><span>{metricLabel(key)}</span><strong>{formatValue(key, item)}</strong></div>)}</div></section>;
}

function RowsTable({ rows, columns }: { rows: DataRow[]; columns?: Array<[string, string]> }) {
  if (!rows.length) return <div className="empty-state">No data available for this selection.</div>;
  const fields = columns ?? Object.keys(rows[0]).slice(0, 8).map((key) => [key, metricLabel(key)] as [string, string]);
  return <div className="table-wrap"><table><thead><tr>{fields.map(([key, label]) => <th key={key}>{label}</th>)}</tr></thead><tbody>{rows.map((row, index) => <tr key={String(row.demo_id ?? row.map ?? row.weapon ?? row.band ?? row.type ?? row.cause ?? index)}>{fields.map(([key]) => <td key={key}>{formatValue(key, row[key])}</td>)}</tr>)}</tbody></table></div>;
}

function SectionTitle({ title }: { title: string }) { return <div className="section-heading"><h2>{title}</h2></div>; }
function asObject(value: unknown): DataRow { return value && typeof value === "object" && !Array.isArray(value) ? value as DataRow : {}; }
function asRows(value: unknown): DataRow[] { return Array.isArray(value) ? value.filter((row): row is DataRow => Boolean(row) && typeof row === "object" && !Array.isArray(row)) : []; }
function finite(value: unknown): number | null { return typeof value === "number" && Number.isFinite(value) ? value : null; }
function fmtMetric(metric: string, value: number): string { return metric.includes("pct") || ["accuracy", "kast", "win_rate", "hs_pct", "open_win_pct"].includes(metric) ? fmtPct(value, 1) : fmtRatio(value, metric === "adr" ? 0 : 2); }
function formatValue(key: string, value: unknown): string {
  if (value == null) return "—";
  if (typeof value === "boolean") return value ? "Yes" : "No";
  if (typeof value === "number") return fmtMetric(key, value);
  if (Array.isArray(value)) return value.length ? `${value.length} items` : "—";
  if (typeof value === "object") return "Details";
  return String(value);
}
function metricLabel(value: string): string { return value.replaceAll("_", " ").replace(/\b\w/g, (letter) => letter.toUpperCase()); }
