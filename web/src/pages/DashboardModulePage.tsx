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
  const { t, language } = useTranslations();
  const filterKey = params.toString() || "period=all";
  const period = params.get("period") ?? "all";
  const query = useQuery({
    queryKey: ["dashboard", "bundle", filterKey, language],
    queryFn: () => api<ModuleBundle>(`/api/dashboard/bundle?${filterKey}&lang=${language}`),
  });
  const current = config[module];
  const title = t(`nav_${module === "aim" ? "shooting" : module}`, current.title);
  const summary = (query.data?.tabs.overview as { summary?: DataRow } | undefined)?.summary;
  const trends = useMemo(() => query.data?.trends ?? {}, [query.data?.trends]);

  return <>
    <PageHeader title={title} description={t(`${module}_caption`, current.description)} trailing={
      <DashboardControls players={query.data?.players} selectedPlayer={query.data?.player ?? ""} maps={query.data?.filter_options?.maps ?? []} weapons={query.data?.filter_options?.weapons ?? []} classes={query.data?.filter_options?.classes ?? []} />
    } />
    {query.isLoading && <div className="state-panel">{t("loading", "Loading dashboard data…")}</div>}
    {query.error && <div className="state-panel state-error">{query.error.message}</div>}
    {query.data?.unsupported_filters?.includes("exclude_multi_target") && <div className="filter-note">{t("filter_multi_target_unsupported", "Multi-target duel exclusion is not supported by the current cached duel schema; it has not been applied.")}</div>}
    {query.data && !query.data.player && <div className="state-panel">{t("dash_no_player", "No player selected. Analyze local demos or configure a Steam account first.")}</div>}
    {query.data && summary && <>
      <div className="module-context"><span>{query.data.counts.matches} {t("module_matches", "matches")}</span><span>{query.data.counts.rounds} {t("module_rounds", "rounds")}</span><span>{query.data.counts.duels} {t("module_duels", "duels")}</span><span>{t("period_label", "Period")}: {period}</span></div>
      {module === "aim" && <AimModule data={query.data.data} trends={trends} />}
      {module === "duels" && <DuelsModule data={query.data.data} byBand={query.data.by_band} byType={query.data.by_duel_type} />}
      {module === "utility" && <UtilityModule data={query.data.data} />}
      {module === "impact" && <ImpactModule data={query.data.data} />}
      {module === "maps" && <MapsModule rows={query.data.by_map} />}
      {module === "progress" && <ProgressModule trends={trends} matches={query.data.matches} more={query.data.more} />}
    </>}
    {query.data && !summary && <div className="state-panel">{t("dash_no_aggregates", "No aggregates are available for the current player and filter selection.")}</div>}
  </>;
}

function AimModule({ data, trends }: { data: Record<string, unknown>; trends: Record<string, DataRow[]> }) {
  const { t } = useTranslations();
  const cond = asObject(data.cond);
  return <>
    <TrendSection trends={trends} metrics={["aim_err", "first_acc", "accuracy", "onhead", "cs_pct"]} />
    <section className="content-section"><SectionTitle title={t("aim_first_shot_advantage", "First-shot advantage")} /><RowsTable rows={asRows(cond.by_first)} t={t} columns={[["case", t("first_shooter", "First shooter")], ["n", t("duel_count", "Duels")], ["wins", t("wins", "Wins")], ["wr", t("win_rate", "Win rate")]]} /></section>
    <section className="content-section"><SectionTitle title={t("aim_error_breakdown", "Aim error breakdown")} /><RowsTable rows={asRows(cond.by_err)} t={t} columns={[["bin", t("error_range", "Error range")], ["n", t("duel_count", "Duels")], ["wins", t("wins", "Wins")], ["wr", t("win_rate", "Win rate")], ["kills_pct", t("kill_share", "Kill share")]]} /></section>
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
    <section className="content-section"><SectionTitle title={t("duels_distance_bands", "Duel distance bands")} /><RowsTable rows={byBand} t={t} columns={[["band", t("col_distance", "Distance")], ["duels", t("duel_count", "Duels")], ["kd", t("m_kd", "K/D")], ["hs_pct", t("headshots", "Headshots")], ["open_win_pct", t("opening_win_rate", "Opening win rate")], ["err_med", t("median_error", "Median error")], ["dur_med", t("median_duration", "Median duration")]]} /></section>
    <section className="content-section"><SectionTitle title={t("duels_types", "Duel types")} /><RowsTable rows={byType} t={t} columns={[["type", t("type", "Type")], ["duels", t("duel_count", "Duels")], ["kd", t("m_kd", "K/D")], ["hs_pct", t("headshots", "Headshots")], ["open_win_pct", t("opening_win_rate", "Opening win rate")], ["traded", t("trades", "Trades")]]} /></section>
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
    <section className="content-section"><SectionTitle title={t("utility_totals", "Utility totals")} /><RowsTable rows={rows} t={t} columns={[["metric", t("metric", "Metric")], ["value", t("value", "Value")]]} /></section>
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
  return <section className="content-section"><SectionTitle title={t("maps_performance", "Map performance")} /><RowsTable rows={rows} t={t} columns={[["map", t("col_mmap", "Map")], ["n", t("module_matches", "Matches")], ["kd", t("m_kd", "K/D")], ["adr", t("col_adr", "ADR")], ["hs_pct", t("headshots", "Headshots")], ["accuracy", t("m_acc", "Accuracy")], ["open_win_pct", t("opening_win_rate", "Opening win rate")], ["win_rate", t("win_rate", "Win rate")], ["rating", t("col_rating", "Rating")], ["kast", t("col_kast", "KAST")]]} /></section>;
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
    <section className="content-section"><SectionTitle title={t("progress_match_history", "Match history")} /><RowsTable rows={matches} t={t} columns={[["played_at", t("date", "Date")], ["map", t("col_mmap", "Map")], ["result", t("col_result", "Result")], ["score", t("score", "Score")], ["rounds", t("module_rounds", "Rounds")], ["kills", t("col_kills", "Kills")], ["deaths", t("col_deaths", "Deaths")], ["kd", t("m_kd", "K/D")], ["adr", t("col_adr", "ADR")], ["rating", t("col_rating", "Rating")]]} /></section>
  </>;
}

function TrendSection({ trends, metrics }: { trends: Record<string, DataRow[]>; metrics: string[] }) {
  return <section className="trend-grid">{metrics.map((metric) => <TrendCard key={metric} metric={metric} rows={trends[metric] ?? []} />)}</section>;
}

function TrendCard({ metric, rows }: { metric: string; rows: DataRow[] }) {
  const { t } = useTranslations();
  const values = rows.map((row) => finite(row.value)).filter((value): value is number => value !== null);
  const points = values.map((value, index) => {
    const min = Math.min(...values), max = Math.max(...values), span = max - min || 1;
    return `${(index / Math.max(values.length - 1, 1)) * 260},${74 - ((value - min) / span) * 64}`;
  }).join(" ");
  const last = values.at(-1);
  return <article className="trend-card"><div><span>{metricLabel(metric, t)}</span><strong>{last === undefined ? "—" : fmtMetric(metric, last)}</strong></div>{values.length > 1 ? <svg viewBox="0 0 260 80" preserveAspectRatio="none"><polyline points={points} /></svg> : <div className="trend-empty">{t("dash_no_samples", "Not enough samples")}</div>}<small>{rows.length} {t("module_matches", "matches")}</small></article>;
}

function DataBlock({ title, value, columns }: { title: string; value: unknown; columns?: Array<[string, string]> }) {
  const { t } = useTranslations();
  if (Array.isArray(value)) return <section className="content-section"><SectionTitle title={title} /><RowsTable rows={asRows(value)} columns={columns} t={t} /></section>;
  return <section className="content-section"><SectionTitle title={title} /><ObjectMetrics title={title} value={asObject(value)} /></section>;
}

function ObjectMetrics({ title, value }: { title: string; value: DataRow }) {
  const { t } = useTranslations();
  const entries = Object.entries(value).filter(([, item]) => item == null || ["string", "number", "boolean"].includes(typeof item));
  if (!entries.length) return <div className="empty-state">{title}: {t("no_data", "No data available for this selection.")}</div>;
  return <section className="content-section"><SectionTitle title={title} /><div className="object-metrics">{entries.slice(0, 16).map(([key, item]) => <div key={key}><span>{metricLabel(key, t)}</span><strong>{formatValue(key, item, t)}</strong></div>)}</div></section>;
}

function RowsTable({ rows, columns, t }: { rows: DataRow[]; columns?: Array<[string, string]>; t?: (key: string, fallback: string) => string }) {
  if (!rows.length) return <div className="empty-state">{t?.("no_data", "No data available for this selection.") ?? "No data available for this selection."}</div>;
  const fields = columns ?? Object.keys(rows[0]).slice(0, 8).map((key) => [key, metricLabel(key, t)] as [string, string]);
  return <div className="table-wrap"><table><thead><tr>{fields.map(([key, label]) => <th key={key}>{label}</th>)}</tr></thead><tbody>{rows.map((row, index) => <tr key={String(row.demo_id ?? row.map ?? row.weapon ?? row.band ?? row.type ?? row.cause ?? index)}>{fields.map(([key]) => <td key={key}>{formatValue(key, row[key])}</td>)}</tr>)}</tbody></table></div>;
}

function SectionTitle({ title }: { title: string }) { return <div className="section-heading"><h2>{title}</h2></div>; }
function asObject(value: unknown): DataRow { return value && typeof value === "object" && !Array.isArray(value) ? value as DataRow : {}; }
function asRows(value: unknown): DataRow[] { return Array.isArray(value) ? value.filter((row): row is DataRow => Boolean(row) && typeof row === "object" && !Array.isArray(row)) : []; }
function finite(value: unknown): number | null { return typeof value === "number" && Number.isFinite(value) ? value : null; }
function fmtMetric(metric: string, value: number): string { return metric.includes("pct") || ["accuracy", "kast", "win_rate", "hs_pct", "open_win_pct", "wr", "first_acc", "onhead", "cs_pct"].includes(metric) ? fmtPct(value, 1) : fmtRatio(value, ["adr", "thrown", "shots", "hits", "n", "duels", "wins"].includes(metric) ? 0 : 2); }
function formatValue(key: string, value: unknown, t?: (key: string, fallback: string) => string): string {
  if (value == null) return "—";
  if (typeof value === "boolean") return value ? (t?.("yes", "Yes") ?? "Yes") : (t?.("no", "No") ?? "No");
  if (typeof value === "number") return fmtMetric(key, value);
  if (key === "result" && value === "win") return t?.("result_win", "Win") ?? "Win";
  if (key === "result" && value === "loss") return t?.("result_loss", "Loss") ?? "Loss";
  if (key === "result" && value === "tie") return t?.("result_tie", "Tie") ?? "Tie";
  if (key === "result" && value === "kill") return t?.("res_kill", "Kill") ?? "Kill";
  if (key === "result" && value === "death") return t?.("res_death", "Death") ?? "Death";
  if ((key === "team" || key === "side") && (value === "CT" || value === "T")) return t?.(value === "CT" ? "side_ct" : "side_t", String(value)) ?? String(value);
  if (key === "weapon" && typeof value === "string") return t?.(`weapon_${value.replace(/^weapon_/, "")}`, value) ?? value;
  if (key === "team" && (value === "CT" || value === "T")) return t?.(value === "CT" ? "side_ct" : "side_t", String(value)) ?? String(value);
  if (Array.isArray(value)) return value.length ? `${value.length} ${t?.("items", "items") ?? "items"}` : "—";
  if (typeof value === "object") return t?.("details", "Details") ?? "Details";
  return String(value);
}
function metricLabel(value: string, t?: (key: string, fallback: string) => string): string {
  const keys: Record<string, string> = { rating: "col_rating", kd: "m_kd", adr: "col_adr", kast: "col_kast", win_rate: "dash_win_rate", aim_err: "m_err", first_acc: "m_first_acc", accuracy: "m_acc", onhead: "m_onhead", cs_pct: "m_cs", weapon: "col_weapon", map: "col_mmap", result: "col_result", round: "col_round", shots: "col_shots", hits: "col_hits", deaths: "col_deaths", kills: "col_kills", n: "duel_count", duels: "duel_count", wr: "win_rate", hs_pct: "headshots", open_win_pct: "opening_win_rate", err_med: "median_error", dur_med: "median_duration", kills_pct: "kill_share", traded: "trades", enemies_flashed: "enemies_flashed", util_dmg: "utility_damage", team_util_dmg: "utility_damage", thrown: "ut_total", flash: "ut_kind_flash", smoke: "ut_kind_smoke", he: "ut_kind_he", molotov: "ut_kind_molotov", decoy: "ut_kind_decoy", played_at: "date", score: "score", rounds: "module_rounds" };
  const fallback = value.replaceAll("_", " ").replace(/\b\w/g, (letter) => letter.toUpperCase());
  return t && keys[value] ? t(keys[value], fallback) : fallback;
}
