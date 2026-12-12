import { useState, type ReactNode } from "react";
import { Link, useNavigate, useParams, useSearchParams } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { api } from "../lib/api";
import { fmtRatio } from "../lib/fmt";
import { useTranslations, type Translate } from "../lib/i18n";
import { PageHeader } from "../components/PageHeader";
import { ReplayCanvas } from "../components/ReplayCanvas";
import { MATCH_FILTER_KEYS, MatchControls } from "../components/MatchControls";
import { DataTable, type SortState, type TablePayload } from "../components/DataTable";
import { RowsTable } from "../components/RowsTable";
import { BarList } from "../components/charts";

type Row = Record<string, unknown>;
interface TeamPart { team: string; name: string; rows: number[]; kinds?: Record<string, number> }
type PartsTable = TablePayload & { parts: TeamPart[] };
interface MatchBundle {
  demo_id: string;
  player: string;
  match: { map: string | null; tickrate: number; players: number; rounds: number };
  filter_options: { weapons: string[]; classes: string[] };
  tabs: {
    overview: { scores: Record<string, { score: number; parts: Array<[string, number]> }>; rounds: Row[]; table: PartsTable | null };
    shooting: { shots: number; hits: number; accuracy_pct: number | null; headshot_hit_pct: number | null; moving_shot_pct: number | null; risky_shot_pct: number | null; counter_strafe_pct: number | null; first_shot_accuracy_pct: number | null; median_aim_error: number | null; median_duel_duration: number | null; hitgroups: Record<string, number>; damage_by_hitgroup: Record<string, number>; table: TablePayload | null };
    duels: { table: TablePayload | null; replay: Record<string, { round: number; tick: number; victim: string }> };
    utility: { known: boolean; table: PartsTable | null };
    map: { map: string | null; points: Row[]; has_positions: boolean; radar_uri: string | null; radar_size: number; has_lower: boolean };
    replay: { rounds: Row[]; has_data: boolean };
  };
}
const tabs = ["overview", "shooting", "duels", "utility", "map", "replay"] as const;
type MatchTab = typeof tabs[number];
const HITGROUPS = ["head", "neck", "chest", "stomach", "left_arm", "right_arm", "left_leg", "right_leg", "other"];
const NADES = ["flash", "smoke", "he", "molotov", "decoy"];

export function MatchPage() {
  const { demoId = "", tab: rawTab = "overview" } = useParams();
  const { t, language } = useTranslations();
  const [searchParams] = useSearchParams();
  const filterParams = new URLSearchParams({ lang: language });
  MATCH_FILTER_KEYS.forEach((key) => searchParams.getAll(key).forEach((value) => filterParams.append(key, value)));
  const filterKey = filterParams.toString();
  const activeTab: MatchTab = tabs.includes(rawTab as MatchTab) ? rawTab as MatchTab : "overview";
  const query = useQuery({
    queryKey: ["match", demoId, filterKey],
    queryFn: () => api<MatchBundle>(`/api/matches/${encodeURIComponent(demoId)}/bundle?${filterKey}`),
    enabled: Boolean(demoId),
    placeholderData: (previous) => previous,
  });
  return <>
    <div className="match-back"><Link to="/matches">← {t("back_to_matches", "Back to matches")}</Link></div>
    {query.isLoading && <div className="state-panel">{t("loading", "Analyzing demo…")}</div>}
    {query.error && <div className="state-panel state-error">{query.error.message}</div>}
    {query.data && <>
      <PageHeader title={query.data.match.map ?? "Match"} description={`${query.data.match.players} ${t("players", "players")} · ${query.data.match.rounds} ${t("rounds", "rounds")} · ${query.data.match.tickrate} ${t("ticks", "tick")}`} trailing={
        <MatchControls rounds={query.data.match.rounds} weapons={query.data.filter_options.weapons} classes={query.data.filter_options.classes} />
      } />
      <nav className="match-tabs" aria-label={t("match_tabs", "Match analysis tabs")}>{tabs.map((item) => <Link key={item} to={`/match/${encodeURIComponent(demoId)}/${item}?${searchParams.toString()}`} className={item === activeTab ? "selected" : ""}>{t(`tab_${item}`, item === "replay" ? "2D replay" : item)}</Link>)}</nav>
      <MatchTabContent tab={activeTab} bundle={query.data} demoId={demoId} t={t} />
    </>}
  </>;
}

function MatchTabContent({ tab, bundle, demoId, t }: { tab: MatchTab; bundle: MatchBundle; demoId: string; t: Translate }) {
  switch (tab) {
    case "overview": return <Overview data={bundle.tabs.overview} t={t} />;
    case "shooting": return <Shooting data={bundle.tabs.shooting} t={t} />;
    case "duels": return <Duels data={bundle.tabs.duels} demoId={demoId} t={t} />;
    case "utility": return <Utility data={bundle.tabs.utility} t={t} />;
    case "map": return <MapPoints data={bundle.tabs.map} t={t} />;
    case "replay": return <Replay demoId={demoId} rounds={bundle.tabs.replay.rounds} />;
  }
}

function Toggle({ label, checked, onChange }: { label: string; checked: boolean; onChange: (value: boolean) => void }) {
  return <label className="map-toggle"><input type="checkbox" checked={checked} onChange={(event) => onChange(event.target.checked)} /> {label}</label>;
}

function Segmented<V extends string>({ value, options, onChange }: { value: V; options: Array<[V, string]>; onChange: (value: V) => void }) {
  return <div className="period-switch">{options.map(([id, label]) => <button key={id} className={value === id ? "selected" : ""} onClick={() => onChange(id)}>{label}</button>)}</div>;
}

/** One table per team (shared sort and column widths) or one table of everybody. */
function TeamTables({ table, t, head }: { table: PartsTable; t: Translate; head?: (part: TeamPart | null) => ReactNode }) {
  const [full, setFull] = useState(false);
  const [mode, setMode] = useState<"team" | "players">("team");
  const [sort, setSort] = useState<SortState>({ key: null, dir: 1 });
  return <>
    <div className="table-controls">
      <Segmented value={mode} onChange={setMode} options={[["team", t("ov_mode_team", "By team")], ["players", t("ov_mode_players", "All players")]]} />
      <Toggle label={t("all_columns", "All columns")} checked={full} onChange={setFull} />
    </div>
    {mode === "players"
      ? <section className="team-block">{head?.(null)}<DataTable payload={table} full={full} sort={sort} onSort={setSort} fixed /></section>
      : table.parts.map((part) => <section className="team-block" key={part.team}>{head?.(part)}<DataTable payload={table} only={part.rows} full={full} sort={sort} onSort={setSort} fixed /></section>)}
  </>;
}

function Overview({ data, t }: { data: MatchBundle["tabs"]["overview"]; t: Translate }) {
  if (!data.table) return <div className="state-panel">{t("no_data", "No data for the selected filters.")}</div>;
  const head = (part: TeamPart | null) => {
    if (!part) return null;
    const score = data.scores[part.team];
    const other = Object.entries(data.scores).find(([team]) => team !== part.team)?.[1]?.score ?? 0;
    return <div className="team-head">
      <h3><strong className={score && score.score > other ? "won" : undefined}>{score?.score ?? "—"}</strong> {part.name}</h3>
      <div className="side-parts" title={t("ov_parts_help", "Rounds won per side")}>{score?.parts.map(([side, n], i) => <span key={i} className={`side-badge ${side.toLowerCase()}`}>{side} · {n}</span>)}</div>
    </div>;
  };
  return <>
    <TeamTables table={data.table} t={t} head={head} />
    <section className="content-section"><div className="section-heading"><h2>{t("round_results", "Round results")}</h2><span>{data.rounds.length} {t("rounds", "rounds")}</span></div><div className="round-strip">{data.rounds.map((round) => <span key={String(round.round)} title={`${t("col_round", "Round")} ${String(round.round)} · ${String(round.reason ?? "unknown")}`} className={`round-dot ${round.winner === "CT" ? "ct" : round.winner === "T" ? "t" : "unknown"}`}>{String(round.round)}</span>)}</div></section>
  </>;
}

function Shooting({ data, t }: { data: MatchBundle["tabs"]["shooting"]; t: Translate }) {
  const metrics: Array<[string, number | null, string]> = [
    [t("m_acc", "Accuracy"), data.accuracy_pct, "%"], [t("m_hs", "Head hits"), data.headshot_hit_pct, "%"], [t("m_moving", "Moving shots"), data.moving_shot_pct, "%"], [t("m_risky", "Risky shots"), data.risky_shot_pct, "%"], [t("m_cs", "Counter-strafe"), data.counter_strafe_pct, "%"], [t("m_first_acc", "First-shot accuracy"), data.first_shot_accuracy_pct, "%"], [t("m_err", "Median aim error"), data.median_aim_error, "°"], [t("m_dur", "Median duel duration"), data.median_duel_duration, "s"],
  ];
  const total = Object.values(data.hitgroups).reduce((sum, n) => sum + n, 0);
  const hits = HITGROUPS.filter((group) => data.hitgroups[group]).map((group) => ({
    key: group, label: t(`hg_${group}`, group.replace("_", " ")), value: data.hitgroups[group],
    note: `${total ? Math.round((data.hitgroups[group] / total) * 100) : 0}% · ${Math.round(data.damage_by_hitgroup[group] ?? 0)} ${t("damage", "dmg")}`,
    muted: group !== "head",
  }));
  return <>
    <div className="metric-grid match-metrics">{metrics.map(([label, value, unit]) => <div className="metric-card" key={label}><span>{label}</span><strong>{value == null ? "—" : `${fmtRatio(value, 1)}${unit}`}</strong></div>)}</div>
    <section className="content-section"><div className="section-heading"><h2>{t("hit_placement", "Hit placement")}</h2><span>{data.hits} {t("col_hits", "hits")} / {data.shots} {t("col_shots", "shots")}</span></div>
      {hits.length ? <div className="chart-card"><BarList items={hits} name={t("col_hits", "Hits")} format={(v) => String(Math.round(v))} /></div> : <div className="empty-state">{t("no_data", "No data for the selected filters.")}</div>}
    </section>
    <section className="content-section"><div className="section-heading"><h2>{t("weapons", "Weapons")}</h2></div>{data.table ? <DataTable payload={data.table} /> : <div className="empty-state">{t("no_data", "No data for the selected filters.")}</div>}</section>
  </>;
}

function Duels({ data, demoId, t }: { data: MatchBundle["tabs"]["duels"]; demoId: string; t: Translate }) {
  const navigate = useNavigate();
  const [full, setFull] = useState(false);
  if (!data.table) return <div className="state-panel">{t("du_none", "No duels for this selection.")}</div>;
  return <>
    <div className="section-heading"><h2>{t("tab_duels", "Duels")}</h2><Toggle label={t("all_columns", "All columns")} checked={full} onChange={setFull} /></div>
    <DataTable payload={data.table} full={full} onRowClick={(row) => {
      const go = data.replay[row.k];
      if (go) navigate(`/match/${encodeURIComponent(demoId)}/replay?round=${go.round}&tick=${go.tick}&victim=${encodeURIComponent(go.victim)}`);
    }} />
    <p className="table-hint">{t("du_click_hint", "Click a duel to open it in the 2D replay.")}</p>
  </>;
}

function Utility({ data, t }: { data: MatchBundle["tabs"]["utility"]; t: Translate }) {
  if (!data.known) return <div className="state-panel">{t("ut_unknown", "Utility data is not available in this demo parse.")}</div>;
  if (!data.table) return <div className="state-panel">{t("ut_none", "No utility thrown.")}</div>;
  const kinds = (part: TeamPart | null) => part?.kinds ?? Object.fromEntries(NADES.map((k) => [k, (data.table?.parts ?? []).reduce((sum, p) => sum + (p.kinds?.[k] ?? 0), 0)]));
  const head = (part: TeamPart | null) => {
    const counts = kinds(part);
    const items = NADES.filter((k) => counts[k]).map((k) => ({ key: k, label: t(`ut_kind_${k}`, k), value: counts[k] }));
    return <div className="team-head team-head-chart">
      <h3>{part?.name ?? t("ov_mode_players", "All players")}</h3>
      {items.length > 0 && <BarList items={items} name={t("ut_total_short", "Thrown")} format={(v) => String(Math.round(v))} />}
    </div>;
  };
  return <TeamTables table={data.table} t={t} head={head} />;
}

function MapPoints({ data, t }: { data: MatchBundle["tabs"]["map"]; t: Translate }) {
  const [show, setShow] = useState<"both" | "kills" | "deaths">("both");
  const [lines, setLines] = useState(true);
  const [level, setLevel] = useState<"upper" | "lower">("upper");
  if (!data.has_positions) return <div className="state-panel">{t("map_no_positions", "No kill/death position data is available for this match.")}</div>;
  const points = data.points.filter((point) => show === "both" || point.result === (show === "kills" ? "kill" : "death"));
  const kills = data.points.filter((point) => point.result === "kill").length;
  const deaths = data.points.length - kills;
  const num = (value: unknown) => (typeof value === "number" && Number.isFinite(value) ? value : null);
  return <section className="map-view-section">
    <div className="section-heading"><h2>{data.map ?? t("tab_map", "Map")} · {t("map_kill_locations", "Kill locations")}</h2><span>{kills} {t("col_kills", "kills")} · {deaths} {t("col_deaths", "deaths")}</span></div>
    <div className="map-controls">
      <Segmented value={show} onChange={setShow} options={[["both", t("res_both", "Both")], ["kills", t("col_kills", "Kills")], ["deaths", t("col_deaths", "Deaths")]]} />
      <Toggle label={t("map_link_killer_victim", "Link killer and victim")} checked={lines} onChange={setLines} />
      {data.has_lower && <Segmented value={level} onChange={setLevel} options={[["upper", t("map_upper", "Upper")], ["lower", t("map_lower", "Lower")]]} />}
    </div>
    <div className="radar-frame">
      <svg viewBox={`0 0 ${data.radar_size} ${data.radar_size}`} role="img" aria-label={`${data.map ?? t("tab_map", "Map")} ${t("map_kill_death_positions", "kill and death positions")}`}>
        {data.radar_uri
          ? <image href={data.radar_uri} x="0" y="0" width={data.radar_size} height={data.radar_size} preserveAspectRatio="none" />
          : <><defs><pattern id="radar-grid" width="100" height="100" patternUnits="userSpaceOnUse"><path d="M 100 0 L 0 0 0 100" fill="none" className="radar-grid-line" /></pattern></defs><rect width="100%" height="100%" fill="var(--surface-2)" /><rect width="100%" height="100%" fill="url(#radar-grid)" /></>}
        {points.map((point, index) => {
          const lower = level === "lower";
          const myOn = !data.has_lower || Boolean(point.my_lower) === lower;
          const oppOn = !data.has_lower || Boolean(point.opp_lower) === lower;
          const color = point.result === "kill" ? "var(--secondary)" : "var(--negative)";
          const mx = num(point.my_px), my = num(point.my_py), ox = num(point.opp_px), oy = num(point.opp_py);
          const title = `${t("col_round", "Round")} ${String(point.round)} · ${t(point.result === "kill" ? "res_kill" : "res_death", String(point.result))} · ${String(point.opponent_name ?? "?")} · ${String(point.weapon ?? "")} · ${fmtRatio(num(point.distance), 0)} u${point.headshot ? ` · ${t("col_hs", "HS")}` : ""}`;
          return <g key={`${String(point.tick)}-${index}`}>
            {lines && myOn && oppOn && mx != null && my != null && ox != null && oy != null && <line x1={mx} y1={my} x2={ox} y2={oy} stroke={color} strokeWidth="2" opacity=".65" />}
            {myOn && mx != null && my != null && <circle cx={mx} cy={my} r="11" fill={color} stroke="var(--surface-1)" strokeWidth="2"><title>{title}</title></circle>}
            {oppOn && ox != null && oy != null && <polygon points={`${ox},${oy - 11} ${ox + 11},${oy} ${ox},${oy + 11} ${ox - 11},${oy}`} fill="var(--surface-1)" stroke={color} strokeWidth="3"><title>{title}</title></polygon>}
          </g>;
        })}
      </svg>
    </div>
    {!data.radar_uri && <div className="filter-note">{t("map_no_radar", "No calibrated radar image is installed for this map. Positions are shown on a normalized coordinate grid.").replace("{map}", data.map ?? "")}</div>}
    <div className="map-legend"><span><i className="legend-circle" /> {t("col_player", "Player")}</span><span><i className="legend-diamond" /> {t("col_opponent", "Opponent")}</span><span><i className="legend-kill" /> {t("res_kill", "Kill")}</span><span><i className="legend-death" /> {t("res_death", "Death")}</span></div>
    <RowsTable rows={data.points} columns={[["round", t("col_round", "Round")], ["result", t("col_result", "Result")], ["opponent_name", t("col_opponent", "Opponent")], ["weapon", t("col_weapon", "Weapon")], ["distance", t("col_distance", "Distance")], ["zone", t("col_zone", "Zone")]]} />
  </section>;
}

function Replay({ demoId, rounds }: { demoId: string; rounds: Row[] }) {
  const { t, language } = useTranslations();
  const [params] = useSearchParams();
  const [round, setRound] = useState(Number(params.get("round") ?? rounds[0]?.round ?? 1));
  const tick = params.get("tick");
  const victim = params.get("victim");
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
    {replay.isLoading && <div className="state-panel">{t("loading_replay", "Loading round timeline…")}</div>}
    {replay.error && <div className="state-panel state-error">{replay.error.message}</div>}
    {replay.data && <ReplayCanvas payload={replay.data} onRound={setRound} />}
  </>;
}
