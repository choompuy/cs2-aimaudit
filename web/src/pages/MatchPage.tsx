import { useState } from "react";
import { Link, useParams, useSearchParams } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { api } from "../lib/api";
import { fmtPct, fmtRatio, fmtSeconds } from "../lib/fmt";
import { PageHeader } from "../components/PageHeader";
import { ReplayCanvas } from "../components/ReplayCanvas";
import { MatchControls } from "../components/MatchControls";
import { useAppStore } from "../store/app";
import { useTranslations } from "../lib/i18n";

type Row = Record<string, unknown>;
interface MatchBundle {
  demo_id: string;
  player: string;
  match: { map: string | null; tickrate: number; players: number; rounds: number };
  counts: { shots: number; duels: number; utility_known: boolean; map_points: number };
  filter_options: { weapons: string[]; classes: string[] };
  tabs: {
    overview: { players: Row[]; scores: Record<string, { score: number; parts: Array<[string, number]> }>; rounds: Row[] };
    shooting: { shots: number; hits: number; accuracy_pct: number | null; headshot_hit_pct: number | null; moving_shot_pct: number | null; risky_shot_pct: number | null; counter_strafe_pct: number | null; first_shot_accuracy_pct: number | null; duel_kills: number; duel_deaths: number; median_aim_error: number | null; median_duel_duration: number | null; hitgroups: Record<string, number>; damage_by_hitgroup: Record<string, number>; weapons: Row[] };
    duels: { rows: Row[]; all_rows: Row[] };
    utility: { known: boolean; players: Row[] };
    map: { map: string | null; points: Row[]; has_positions: boolean; radar_uri: string | null; radar_size: number; has_lower: boolean };
    replay: { rounds: Row[]; has_data: boolean };
  };
}
const tabs = ["overview", "shooting", "duels", "utility", "map", "replay"] as const;
type MatchTab = typeof tabs[number];

export function MatchPage() {
  const { demoId = "", tab: rawTab = "overview" } = useParams();
  const { t } = useTranslations();
  const [searchParams] = useSearchParams();
  const filterParams = new URLSearchParams();
  for (const key of ["side", "round_from", "round_to", "weapons", "classes", "results", "distance_min", "distance_max"]) {
    searchParams.getAll(key).forEach((value) => filterParams.append(key, value));
  }
  const filterKey = filterParams.toString();
  const activeTab: MatchTab = tabs.includes(rawTab as MatchTab) ? rawTab as MatchTab : "overview";
  const query = useQuery({ queryKey: ["match", demoId, filterKey], queryFn: () => api<MatchBundle>(`/api/matches/${encodeURIComponent(demoId)}/bundle${filterKey ? `?${filterKey}` : ""}`), enabled: Boolean(demoId) });
  return <>
    <div className="match-back"><Link to="/matches">← {t("back_to_matches", "Back to matches")}</Link></div>
    {query.isLoading && <div className="state-panel">{t("loading", "Loading demo analysis…")}</div>}
    {query.error && <div className="state-panel state-error">{query.error.message}</div>}
    {query.data && <>
      <PageHeader title={query.data.match.map ?? "Match"} description={`${query.data.match.players} ${t("players", "players")} · ${query.data.match.rounds} ${t("rounds", "rounds")} · ${query.data.match.tickrate} ${t("ticks", "tick")}`} trailing={
        <MatchControls rounds={query.data.match.rounds} weapons={query.data.filter_options.weapons} classes={query.data.filter_options.classes} />
      } />
      <nav className="match-tabs" aria-label={t("match_tabs", "Match analysis tabs")}>{tabs.map((item) => <Link key={item} to={`/match/${encodeURIComponent(demoId)}/${item}`} className={item === activeTab ? "selected" : ""}>{t(`tab_${item}`, item === "replay" ? "2D replay" : item)}</Link>)}</nav>
      <MatchTabContent tab={activeTab} bundle={query.data} demoId={demoId} />
    </>}
  </>;
}

function MatchTabContent({ tab, bundle, demoId }: { tab: MatchTab; bundle: MatchBundle; demoId: string }) {
  switch (tab) {
    case "overview": return <Overview data={bundle.tabs.overview} />;
    case "shooting": return <Shooting data={bundle.tabs.shooting} />;
    case "duels": return <Duels data={bundle.tabs.duels.rows} demoId={demoId} player={bundle.player} />;
    case "utility": return <Utility data={bundle.tabs.utility} />;
    case "map": return <MapPoints data={bundle.tabs.map} />;
    case "replay": return <Replay demoId={demoId} rounds={bundle.tabs.replay.rounds} />;
  }
}

function Overview({ data }: { data: MatchBundle["tabs"]["overview"] }) {
  const { t } = useTranslations();
  return <>
    <div className="score-strip">{(["T", "CT"] as const).map((side) => <div className={`team-score ${side.toLowerCase()}`} key={side}><span>{side}</span><strong>{data.scores[side]?.score ?? 0}</strong></div>)}</div>
    <DataTable rows={data.players} t={t} columns={[
      ["player", t("col_player", "Player")], ["team", t("col_team", "Team")], ["kills", t("col_kills", "Kills")], ["deaths", t("col_deaths", "Deaths")], ["kd_ratio", t("col_kdr", "K/D")], ["rating", t("col_rating", "Rating")], ["adr", t("col_adr", "ADR")], ["kast", t("col_kast", "KAST")], ["accuracy", t("col_accuracy", "Accuracy")],
    ]} />
    <section className="content-section"><div className="section-heading"><h2>{t("round_results", "Round results")}</h2><span>{data.rounds.length} {t("rounds", "rounds")}</span></div><div className="round-strip">{data.rounds.map((round) => <span key={String(round.round)} title={`${t("col_round", "Round")} ${String(round.round)} · ${String(round.reason ?? "unknown")}`} className={`round-dot ${round.winner === "CT" ? "ct" : round.winner === "T" ? "t" : "unknown"}`}>{String(round.round)}</span>)}</div></section>
  </>;
}

function Shooting({ data }: { data: MatchBundle["tabs"]["shooting"] }) {
  const { t } = useTranslations();
  const metrics: Array<[string, number | null, string]> = [
    [t("m_acc", "Accuracy"), data.accuracy_pct, "%"], [t("m_hs", "Head hits"), data.headshot_hit_pct, "%"], [t("m_moving", "Moving shots"), data.moving_shot_pct, "%"], [t("m_risky", "Risky shots"), data.risky_shot_pct, "%"], [t("m_cs", "Counter-strafe"), data.counter_strafe_pct, "%"], [t("m_first_acc", "First-shot accuracy"), data.first_shot_accuracy_pct, "%"], [t("m_err", "Median aim error"), data.median_aim_error, "°"], [t("m_dur", "Median duel duration"), data.median_duel_duration, "s"],
  ];
  return <>
    <div className="metric-grid match-metrics">{metrics.map(([label, value, unit]) => <div className="metric-card" key={label}><span>{label}</span><strong>{value == null ? "—" : `${fmtRatio(value, 1)}${unit}`}</strong></div>)}</div>
    <section className="content-section"><div className="section-heading"><h2>{t("hit_placement", "Hit placement")}</h2><span>{data.hits} {t("col_hits", "hits")} / {data.shots} {t("col_shots", "shots")}</span></div><DataTable rows={Object.entries(data.hitgroups).map(([hitgroup, count]) => ({ hitgroup, count, damage: data.damage_by_hitgroup[hitgroup] ?? 0 }))} t={t} columns={[["hitgroup", t("hitgroup", "Hitgroup")], ["count", t("col_hits", "Hits")], ["damage", t("damage", "Damage")]]} /></section>
    <section className="content-section"><div className="section-heading"><h2>{t("weapons", "Weapons")}</h2></div><DataTable rows={data.weapons} t={t} columns={[["weapon", t("col_weapon", "Weapon")], ["shots", t("col_shots", "Shots")], ["hits", t("col_hits", "Hits")], ["accuracy", t("col_accuracy", "Accuracy")], ["moving", t("col_moving_w", "Moving")], ["risky", t("col_risky_w", "Risky")]]} /></section>
  </>;
}

function Duels({ data, demoId, player }: { data: Row[]; demoId: string; player: string }) {
  const { t } = useTranslations();
  const labels = [t("tab_replay", "Replay"), t("col_round", "Round"), t("col_result", "Result"), t("col_opponent", "Opponent"), t("col_weapon", "Weapon"), t("col_distance", "Distance"), t("col_first", "First shot"), t("col_err", "Aim error"), t("col_duration", "Duration"), t("col_speed", "Speed")];
  return <><div className="section-heading"><h2>{t("tab_duels", "Duels")}</h2><span>{data.length} {t("engagements", "engagements")}</span></div><div className="table-wrap"><table><thead><tr>{labels.map((label) => <th key={label}>{label}</th>)}</tr></thead><tbody>{data.map((row, index) => {
    const victim = row.result === "death" ? player : String(row.opponent ?? "");
    const href = `/match/${encodeURIComponent(demoId)}/replay?round=${String(row.round)}&tick=${String(row.tick)}&victim=${encodeURIComponent(victim)}`;
    return <tr key={String(row.tick ?? index)}><td><Link className="match-open" to={href}>{t("watch", "Watch")}</Link></td>{[["round", "Round"], ["result", "Result"], ["opponent_name", "Opponent"], ["weapon", "Weapon"], ["distance", "Distance"], ["first", "First shot"], ["my_err", "Aim error"], ["duration_s", "Duration"], ["my_speed", "Speed"]].map(([key]) => <td key={key}>{formatCell(key, row[key], t)}</td>)}</tr>;
  })}</tbody></table></div></>;
}

function Utility({ data }: { data: MatchBundle["tabs"]["utility"] }) {
  const { t } = useTranslations();
  if (!data.known) return <div className="state-panel">{t("ut_unknown", "Utility data is not available in this demo parse.")}</div>;
  return <><div className="section-heading"><h2>{t("ut_title", "Utility usage")}</h2><span>{data.players.length} {t("players", "players")}</span></div><DataTable rows={data.players} t={t} columns={[["player", t("col_player", "Player")], ["thrown", t("ut_total", "Thrown")], ["flash", t("ut_kind_flash", "Flash")], ["smoke", t("ut_kind_smoke", "Smoke")], ["he", t("ut_kind_he", "HE")], ["molotov", t("ut_kind_molotov", "Molotov")], ["enemies_flashed", t("enemies_flashed", "Enemies flashed")], ["util_dmg", t("utility_damage", "Utility damage")], ["unused", t("unused", "Unused")]]} /></>;
}

function MapPoints({ data }: { data: MatchBundle["tabs"]["map"] }) {
  const { t } = useTranslations();
  const [show, setShow] = useState<"both" | "kills" | "deaths">("both");
  const [lines, setLines] = useState(true);
  const [level, setLevel] = useState<"upper" | "lower">("upper");
  if (!data.has_positions) return <div className="state-panel">{t("map_no_positions", "No kill/death position data is available for this match.")}</div>;
  const points = data.points.filter((point) => show === "both" || point.result === (show === "kills" ? "kill" : "death"));
  const kills = data.points.filter((point) => point.result === "kill").length;
  const deaths = data.points.filter((point) => point.result === "death").length;
  return <section className="map-view-section">
    <div className="section-heading"><h2>{data.map ?? t("tab_map", "Map")} · {t("map_kill_locations", "Kill locations")}</h2><span>{kills} {t("col_kills", "kills")} · {deaths} {t("col_deaths", "deaths")}</span></div>
    <div className="map-controls">
      <div className="period-switch">{(["both", "kills", "deaths"] as const).map((value) => <button key={value} className={show === value ? "selected" : ""} onClick={() => setShow(value)}>{t(value === "both" ? "res_both" : value === "kills" ? "col_kills" : "col_deaths", value)}</button>)}</div>
      <label className="map-toggle"><input type="checkbox" checked={lines} onChange={(event) => setLines(event.target.checked)} /> {t("map_link_killer_victim", "Link killer and victim")}</label>
      {data.has_lower && <div className="period-switch"><button className={level === "upper" ? "selected" : ""} onClick={() => setLevel("upper")}>{t("map_upper", "Upper")}</button><button className={level === "lower" ? "selected" : ""} onClick={() => setLevel("lower")}>{t("map_lower", "Lower")}</button></div>}
    </div>
    <div className="radar-frame">
      <svg viewBox={`0 0 ${data.radar_size} ${data.radar_size}`} role="img" aria-label={`${data.map ?? t("tab_map", "Map")} ${t("map_kill_death_positions", "kill and death positions")}`}>
        {!data.radar_uri && <><defs><pattern id="radar-grid" width="100" height="100" patternUnits="userSpaceOnUse"><path d="M 100 0 L 0 0 0 100" fill="none" className="radar-grid-line" /></pattern></defs><rect width="100%" height="100%" fill="var(--surface-2)" /><rect width="100%" height="100%" fill="url(#radar-grid)" /></>}
        {data.radar_uri && <image href={data.radar_uri} x="0" y="0" width={data.radar_size} height={data.radar_size} preserveAspectRatio="none" />}
        {points.map((point, index) => {
          const myOn = !data.has_lower || Boolean(point.my_lower) === (level === "lower");
          const oppOn = !data.has_lower || Boolean(point.opp_lower) === (level === "lower");
          const color = point.result === "kill" ? "var(--secondary)" : "var(--negative)";
          const title = `Round ${String(point.round)} · ${String(point.result)} · ${String(point.opponent_name ?? "Unknown")} · ${String(point.weapon ?? "")} · ${fmtRatio(typeof point.distance === "number" ? point.distance : null, 0)} units${point.headshot ? " · Headshot" : ""}`;
          const oppKnown = typeof point.opp_px === "number" && Number.isFinite(point.opp_px) && typeof point.opp_py === "number" && Number.isFinite(point.opp_py);
          return <g key={`${String(point.tick)}-${index}`}>
            {lines && myOn && oppOn && oppKnown && <line x1={point.my_px as number} y1={point.my_py as number} x2={point.opp_px as number} y2={point.opp_py as number} stroke={color} strokeWidth="2" opacity=".65" />}
            {myOn && <circle cx={point.my_px as number} cy={point.my_py as number} r="11" fill={color} stroke="var(--surface-1)" strokeWidth="2"><title>{title}</title></circle>}
            {oppOn && oppKnown && <polygon points={`${Number(point.opp_px)},${Number(point.opp_py) - 11} ${Number(point.opp_px) + 11},${Number(point.opp_py)} ${Number(point.opp_px)},${Number(point.opp_py) + 11} ${Number(point.opp_px) - 11},${Number(point.opp_py)}`} fill="var(--surface-1)" stroke={color} strokeWidth="3"><title>{title}</title></polygon>}
          </g>;
        })}
      </svg>
    </div>
    {!data.radar_uri && <div className="filter-note">{t("map_no_radar", "No calibrated radar image is installed for this map. Positions are shown on a normalized coordinate grid.").replace("{map}", data.map ?? "")}</div>}
    <div className="map-legend"><span><i className="legend-circle" /> {t("col_player", "Player")}</span><span><i className="legend-diamond" /> {t("col_opponent", "Opponent")}</span><span><i className="legend-kill" /> {t("res_kill", "Kill")}</span><span><i className="legend-death" /> {t("res_death", "Death")}</span></div>
    <DataTable rows={data.points} t={t} columns={[["round", t("col_round", "Round")], ["result", t("col_result", "Result")], ["opponent_name", t("col_opponent", "Opponent")], ["weapon", t("col_weapon", "Weapon")], ["distance", t("col_distance", "Distance")], ["zone", t("col_zone", "Zone")], ["my_x", "X"], ["my_y", "Y"]]} />
  </section>;
}

function Replay({ demoId, rounds }: { demoId: string; rounds: Row[] }) {
  const { t } = useTranslations();
  const [params] = useSearchParams();
  const [round, setRound] = useState(Number(params.get("round") ?? rounds[0]?.round ?? 1));
  const tick = params.get("tick");
  const victim = params.get("victim");
  const language = useAppStore((state) => state.language);
  const replay = useQuery({
    queryKey: ["match-replay", demoId, round, language, tick, victim],
    queryFn: () => {
      const query = new URLSearchParams({ lang: language });
      if (tick) query.set("tick", tick);
      if (victim) query.set("victim", victim);
      return api<Record<string, unknown>>(`/api/matches/${encodeURIComponent(demoId)}/replay/${round}/payload?${query.toString()}`);
    },
    enabled: rounds.length > 0,
  });
  return <>
    {replay.isLoading && <div className="state-panel">{t("loading", "Loading round timeline…")}</div>}
    {replay.error && <div className="state-panel state-error">{replay.error.message}</div>}
    {replay.data && <ReplayCanvas payload={replay.data} onRound={setRound} />}
  </>;
}

function DataTable({ rows, columns, t }: { rows: Row[]; columns: Array<[string, string]>; t?: (key: string, fallback: string) => string }) {
  if (!rows.length) return <div className="empty-state">{t?.("no_data", "No data for this selection.") ?? "No data for this selection."}</div>;
  return <div className="table-wrap"><table><thead><tr>{columns.map(([key, label]) => <th key={key}>{label}</th>)}</tr></thead><tbody>{rows.map((row, index) => <tr key={String(row.sid ?? row.tick ?? row.round ?? index)}>{columns.map(([key]) => <td key={key}>{formatCell(key, row[key], t)}</td>)}</tr>)}</tbody></table></div>;
}

function formatCell(key: string, value: unknown, t?: (key: string, fallback: string) => string): string {
  if (value == null || value === "") return "—";
  if (key === "result" && value === "kill") return t?.("res_kill", "Kill") ?? "Kill";
  if (key === "result" && value === "death") return t?.("res_death", "Death") ?? "Death";
  if (key === "weapon" && typeof value === "string") return t?.(`weapon_${value.replace(/^weapon_/, "")}`, value) ?? value;
  if (key === "team" && (value === "CT" || value === "T")) return t?.(value === "CT" ? "side_ct" : "side_t", String(value)) ?? String(value);
  if (typeof value === "boolean") return value ? (t?.("yes", "Yes") ?? "Yes") : (t?.("no", "No") ?? "No");
  if (typeof value === "number") {
    if (key.includes("pct") || ["accuracy", "moving", "risky", "kast"].includes(key)) return fmtPct(value, 1);
    if (key.includes("duration") || key === "duration_s") return fmtSeconds(value);
    return fmtRatio(value, key === "round" || key === "kills" || key === "deaths" || key === "shots" || key === "hits" ? 0 : 2);
  }
  return String(value);
}
