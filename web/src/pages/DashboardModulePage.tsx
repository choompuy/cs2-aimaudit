import { useSearchParams } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { api } from "../lib/api";
import { finite, fmtMetric, formatCell, metricLabel } from "../lib/cells";
import { useTranslations } from "../lib/i18n";
import { PageHeader } from "../components/PageHeader";
import { DashboardControls } from "../components/DashboardControls";
import { PendingStats } from "../components/PendingStats";
import { RowsTable } from "../components/RowsTable";
import { TrendChart } from "../components/charts";

type DataRow = Record<string, unknown>;
interface ModuleBundle {
  player: string | null;
  counts: { matches: number; rounds: number; duels: number; pending?: number };
  data: Record<string, unknown>;
  summary?: DataRow | null;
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
  const { t, language } = useTranslations();
  const filterKey = params.toString() || "period=all";
  const period = params.get("period") ?? "all";
  const query = useQuery({
    queryKey: ["dashboard", "bundle", filterKey, language],
    queryFn: () => api<ModuleBundle>(`/api/dashboard/bundle?${filterKey}&lang=${language}`),
  });
  const current = config[module];
  const title = t(`nav_${module === "aim" ? "shooting" : module}`, current.title);
  const summary = query.data?.summary;
  const trends = query.data?.trends ?? {};

  return <>
    <PageHeader title={title} description={t(`${module}_caption`, current.description)} trailing={
      <DashboardControls players={query.data?.players} selectedPlayer={query.data?.player ?? ""} maps={query.data?.filter_options?.maps ?? []} weapons={query.data?.filter_options?.weapons ?? []} classes={query.data?.filter_options?.classes ?? []} />
    } />
    {query.isLoading && <div className="state-panel">{t("loading_dashboard", "Loading dashboard data…")}</div>}
    {query.error && <div className="state-panel state-error">{query.error.message}</div>}
    {query.data && <PendingStats pending={query.data.counts?.pending ?? 0} filterKey={filterKey} />}
    {query.data?.unsupported_filters?.includes("exclude_multi_target") && <div className="filter-note">{t("filter_multi_target_unsupported", "Multi-target duel exclusion is not supported by the current cached duel schema; it has not been applied.")}</div>}
    {query.data && !query.data.player && <div className="state-panel">{t("dash_no_player", "No player selected. Analyze a demo or configure a Steam account to populate the dashboard.")}</div>}
    {query.data && summary && <>
      <div className="module-context"><span>{query.data.counts.matches} {t("module_matches", "matches")}</span><span>{query.data.counts.rounds} {t("module_rounds", "rounds")}</span><span>{query.data.counts.duels} {t("module_duels", "duels")}</span><span>{t("period_label", "Period")}: {period}</span></div>
      {module === "aim" && <AimModule data={query.data.data} trends={trends} />}
      {module === "duels" && <DuelsModule data={query.data.data} byBand={query.data.by_band} byType={query.data.by_duel_type} />}
      {module === "utility" && <UtilityModule data={query.data.data} />}
      {module === "impact" && <ImpactModule data={query.data.data} />}
      {module === "maps" && <MapsModule rows={query.data.by_map} />}
      {module === "progress" && <ProgressModule trends={trends} matches={query.data.matches} more={query.data.more} />}
    </>}
    {query.data && !summary && <div className="state-panel">{t("dash_no_aggregates", "No dashboard aggregates are available yet. Analyze one or more local demos first.")}</div>}
  </>;
}

function AimModule({ data, trends }: { data: Record<string, unknown>; trends: Record<string, DataRow[]> }) {
  const { t } = useTranslations();
  const cond = asObject(data.cond);
  return <>
    <TrendSection trends={trends} metrics={["aim_err", "first_acc", "accuracy", "onhead", "cs_pct"]} />
    <section className="content-section"><SectionTitle title={t("aim_first_shot_advantage", "First-shot advantage")} /><RowsTable rows={asRows(cond.by_first)} columns={[["case", t("first_shooter", "First shooter")], ["n", t("duel_count", "Duels")], ["wins", t("wins", "Wins")], ["wr", t("win_rate", "Win rate")]]} /></section>
    <section className="content-section"><SectionTitle title={t("aim_error_breakdown", "Aim error breakdown")} /><RowsTable rows={asRows(cond.by_err)} columns={[["bin", t("error_range", "Error range")], ["n", t("duel_count", "Duels")], ["wins", t("wins", "Wins")], ["wr", t("win_rate", "Win rate")], ["kills_pct", t("kill_share", "Kill share")]]} /></section>
    <div className="two-col-blocks">
      <DataBlock title={t("aim_lost_duel_causes", "Lost duel causes")} value={data.loss} columns={[["cause", t("cause", "Cause")], ["n", t("duel_count", "Duels")], ["share", t("share", "Share")]]} />
      <DataBlock title={t("aim_weapon_ladder", "Weapon performance")} value={data.ladder} columns={[["weapon", t("col_weapon", "Weapon")], ["shots", t("col_shots", "Shots")], ["hits", t("col_hits", "Hits")], ["accuracy", t("col_accuracy", "Accuracy")], ["kd", t("m_kd", "K/D")]]} />
      <DataBlock title={t("aim_hit_placement", "Hit placement")} value={data.hitgroups} columns={[["hitgroup", t("hitgroup", "Hitgroup")], ["hits", t("col_hits", "Hits")], ["share", t("share", "Share")]]} />
      <DataBlock title={t("aim_speed_accuracy", "Movement accuracy")} value={data.speed_acc} columns={[["band", t("movement", "Movement")], ["shots", t("col_shots", "Shots")], ["accuracy", t("col_accuracy", "Accuracy")]]} />
    </div>
    <ObjectMetrics title={t("aim_risk_validation", "Risk model validation")} value={asObject(data.risky_val)} />
    <ObjectMetrics title={t("aim_bias", "Aim bias")} value={asObject(data.bias)} />
  </>;
}

function DuelsModule({ data, byBand, byType }: { data: Record<string, unknown>; byBand: DataRow[]; byType: DataRow[] }) {
  const { t } = useTranslations();
  const cond = asObject(data.cond);
  return <>
    <section className="content-section"><SectionTitle title={t("duels_distance_bands", "Duel distance bands")} /><RowsTable rows={byBand} columns={[["band", t("col_distance", "Distance")], ["duels", t("duel_count", "Duels")], ["kd", t("m_kd", "K/D")], ["hs_pct", t("headshots", "Headshots")], ["open_win_pct", t("opening_win_rate", "Opening win rate")], ["err_med", t("median_error", "Median error")], ["dur_med", t("median_duration", "Median duration")]]} /></section>
    <section className="content-section"><SectionTitle title={t("duels_types", "Duel types")} /><RowsTable rows={byType} columns={[["type", t("type", "Type")], ["duels", t("duel_count", "Duels")], ["kd", t("m_kd", "K/D")], ["hs_pct", t("headshots", "Headshots")], ["open_win_pct", t("opening_win_rate", "Opening win rate")], ["traded", t("trades", "Trades")]]} /></section>
    <div className="two-col-blocks">
      <DataBlock title={t("duels_loss_causes", "Lost duel causes")} value={data.loss} columns={[["cause", t("cause", "Cause")], ["n", t("duel_count", "Duels")], ["share", t("share", "Share")]]} />
      <DataBlock title={t("duels_trade_funnel", "Trade funnel")} value={data.funnel} />
      <DataBlock title={t("duels_first_shot_winrate", "First-shot win rate")} value={cond.by_first} columns={[["case", t("first_shooter", "First shooter")], ["n", t("duel_count", "Duels")], ["wins", t("wins", "Wins")], ["wr", t("win_rate", "Win rate")]]} />
    </div>
  </>;
}

function UtilityModule({ data }: { data: Record<string, unknown> }) {
  const { t } = useTranslations();
  const util = asObject(data.util);
  const rows = ["thrown", "flash", "smoke", "he", "molotov", "decoy", "enemies_flashed", "enemy_blind_s", "team_flashed", "flash_assists", "util_dmg", "team_util_dmg", "unused_value"]
    .filter((key) => util[key] !== undefined).map((key) => ({ metric: key, value: util[key] }));
  return <>
    <section className="content-section"><SectionTitle title={t("utility_totals", "Utility totals")} /><RowsTable rows={rows} columns={[["metric", t("metric", "Metric")], ["value", t("value", "Value")]]} /></section>
    <div className="two-col-blocks">
      <DataBlock title={t("utility_quality", "Utility quality")} value={data.util} />
      <DataBlock title={t("impact_isolation", "Isolation at death")} value={data.iso} />
    </div>
  </>;
}

function ImpactModule({ data }: { data: Record<string, unknown> }) {
  const { t } = useTranslations();
  return <>
    <ObjectMetrics title={t("impact_scores", "Composite scores")} value={asObject(data.scores)} />
    <div className="two-col-blocks">
      <DataBlock title={t("impact_kast", "KAST components")} value={data.kast} />
      <DataBlock title={t("impact_trade_funnel", "Trade funnel")} value={data.funnel} />
      <DataBlock title={t("impact_isolation", "Isolation at death")} value={data.iso} />
      <DataBlock title={t("impact_timing", "Event timing")} value={data.timing} />
    </div>
  </>;
}

function MapsModule({ rows }: { rows: DataRow[] }) {
  const { t } = useTranslations();
  return <section className="content-section"><SectionTitle title={t("maps_performance", "Map performance")} /><RowsTable rows={rows} columns={[["map", t("col_mmap", "Map")], ["n", t("module_matches", "Matches")], ["kd", t("m_kd", "K/D")], ["adr", t("col_adr", "ADR")], ["hs_pct", t("headshots", "Headshots")], ["accuracy", t("m_acc", "Accuracy")], ["open_win_pct", t("opening_win_rate", "Opening win rate")], ["win_rate", t("win_rate", "Win rate")], ["rating", t("col_rating", "Rating")], ["kast", t("col_kast", "KAST")]]} /></section>;
}

function ProgressModule({ trends, matches, more }: { trends: Record<string, DataRow[]>; matches: DataRow[]; more: Record<string, unknown> }) {
  const { t } = useTranslations();
  return <>
    <TrendSection trends={trends} metrics={["rating", "kd", "adr", "kast", "win_rate"]} />
    <div className="two-col-blocks">
      <DataBlock title={t("progress_records", "Records")} value={more.records} />
      <DataBlock title={t("progress_form", "Form")} value={more.form} />
      <DataBlock title={t("progress_multikills", "Multikills")} value={more.multikills} />
      <DataBlock title={t("progress_clutches", "Clutches")} value={more.clutches} />
    </div>
    <section className="content-section"><SectionTitle title={t("progress_match_history", "Match history")} /><RowsTable rows={matches} columns={[["played_at", t("date", "Date")], ["map", t("col_mmap", "Map")], ["result", t("col_result", "Result")], ["score", t("score", "Score")], ["rounds", t("module_rounds", "Rounds")], ["kills", t("col_kills", "Kills")], ["deaths", t("col_deaths", "Deaths")], ["kd", t("m_kd", "K/D")], ["adr", t("col_adr", "ADR")], ["rating", t("col_rating", "Rating")]]} /></section>
  </>;
}

function TrendSection({ trends, metrics }: { trends: Record<string, DataRow[]>; metrics: string[] }) {
  return <section className="trend-grid">{metrics.map((metric) => <TrendCard key={metric} metric={metric} rows={trends[metric] ?? []} />)}</section>;
}

function TrendCard({ metric, rows }: { metric: string; rows: DataRow[] }) {
  const { t } = useTranslations();
  const points = rows.map((row) => ({ value: finite(row.value), roll: finite(row.roll), label: typeof row.played_at === "string" ? row.played_at.slice(0, 10) : undefined }));
  const last = points.findLast((p) => p.value != null)?.value;
  const format = (v: number) => fmtMetric(metric, v);
  return <article className="trend-card">
    <div><span>{metricLabel(metric, t)}</span><strong>{last == null ? "—" : format(last)}</strong></div>
    {points.filter((p) => p.value != null).length > 1
      ? <TrendChart points={points} format={format} valueName={t("trend_value", "Match")} rollName={t("trend_roll", "Rolling mean")} />
      : <div className="trend-empty">{t("dash_no_samples", "Not enough samples")}</div>}
    <small>{rows.length} {t("module_matches", "matches")}</small>
  </article>;
}

function DataBlock({ title, value, columns }: { title: string; value: unknown; columns?: Array<[string, string]> }) {
  if (Array.isArray(value)) return <section className="content-section"><SectionTitle title={title} /><RowsTable rows={asRows(value)} columns={columns} /></section>;
  return <ObjectMetrics title={title} value={asObject(value)} />;
}

function ObjectMetrics({ title, value }: { title: string; value: DataRow }) {
  const { t } = useTranslations();
  const entries = Object.entries(value).filter(([, item]) => item == null || ["string", "number", "boolean"].includes(typeof item));
  return <section className="content-section"><SectionTitle title={title} />
    {entries.length
      ? <div className="object-metrics">{entries.slice(0, 16).map(([key, item]) => <div key={key}><span>{metricLabel(key, t)}</span><strong>{formatCell(key, item, t)}</strong></div>)}</div>
      : <div className="empty-state">{t("no_data", "No data for the selected filters.")}</div>}
  </section>;
}

function SectionTitle({ title }: { title: string }) { return <div className="section-heading"><h2>{title}</h2></div>; }
function asObject(value: unknown): DataRow { return value && typeof value === "object" && !Array.isArray(value) ? value as DataRow : {}; }
function asRows(value: unknown): DataRow[] { return Array.isArray(value) ? value.filter((row): row is DataRow => Boolean(row) && typeof row === "object" && !Array.isArray(row)) : []; }
