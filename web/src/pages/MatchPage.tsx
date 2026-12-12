import { useState } from "react";
import { Link, useParams, useSearchParams } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { api } from "../lib/api";
import { fmtPct, fmtRatio, fmtSeconds } from "../lib/fmt";
import { PageHeader } from "../components/PageHeader";
import { ReplayCanvas } from "../components/ReplayCanvas";
import { MatchControls } from "../components/MatchControls";
import { useAppStore } from "../store/app";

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
    map: { map: string | null; points: Row[]; has_positions: boolean };
    replay: { rounds: Row[]; has_data: boolean };
  };
}
const tabs = ["overview", "shooting", "duels", "utility", "map", "replay"] as const;
type MatchTab = typeof tabs[number];
const titles: Record<MatchTab, string> = { overview: "Overview", shooting: "Shooting", duels: "Duels", utility: "Utility", map: "Map", replay: "2D Replay" };

export function MatchPage() {
  const { demoId = "", tab: rawTab = "overview" } = useParams();
  const [searchParams] = useSearchParams();
  const filterParams = new URLSearchParams();
  for (const key of ["side", "round_from", "round_to", "weapons", "classes", "results", "distance_min", "distance_max"]) {
    searchParams.getAll(key).forEach((value) => filterParams.append(key, value));
  }
  const filterKey = filterParams.toString();
  const activeTab: MatchTab = tabs.includes(rawTab as MatchTab) ? rawTab as MatchTab : "overview";
  const query = useQuery({ queryKey: ["match", demoId, filterKey], queryFn: () => api<MatchBundle>(`/api/matches/${encodeURIComponent(demoId)}/bundle${filterKey ? `?${filterKey}` : ""}`), enabled: Boolean(demoId) });
  return <>
    <div className="match-back"><Link to="/matches">← Back to matches</Link></div>
    {query.isLoading && <div className="state-panel">Loading demo analysis…</div>}
    {query.error && <div className="state-panel state-error">{query.error.message}</div>}
    {query.data && <>
      <PageHeader title={query.data.match.map ?? "Match"} description={`${query.data.match.players} players · ${query.data.match.rounds} rounds · ${query.data.match.tickrate} tick`} trailing={
        <MatchControls rounds={query.data.match.rounds} weapons={query.data.filter_options.weapons} classes={query.data.filter_options.classes} />
      } />
      <nav className="match-tabs" aria-label="Match analysis tabs">{tabs.map((item) => <Link key={item} to={`/match/${encodeURIComponent(demoId)}/${item}`} className={item === activeTab ? "selected" : ""}>{titles[item]}</Link>)}</nav>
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
  return <>
    <div className="score-strip">{(["T", "CT"] as const).map((side) => <div className={`team-score ${side.toLowerCase()}`} key={side}><span>{side}</span><strong>{data.scores[side]?.score ?? 0}</strong></div>)}</div>
    <DataTable rows={data.players} columns={[
      ["player", "Player"], ["team", "Team"], ["kills", "K"], ["deaths", "D"], ["kd_ratio", "K/D"], ["rating", "Rating"], ["adr", "ADR"], ["kast", "KAST"], ["accuracy", "Accuracy"],
    ]} />
    <section className="content-section"><div className="section-heading"><h2>Round results</h2><span>{data.rounds.length} rounds</span></div><div className="round-strip">{data.rounds.map((round) => <span key={String(round.round)} title={`Round ${String(round.round)} · ${String(round.reason ?? "unknown")}`} className={`round-dot ${round.winner === "CT" ? "ct" : round.winner === "T" ? "t" : "unknown"}`}>{String(round.round)}</span>)}</div></section>
  </>;
}

function Shooting({ data }: { data: MatchBundle["tabs"]["shooting"] }) {
  const metrics: Array<[string, number | null, string]> = [
    ["Accuracy", data.accuracy_pct, "%"], ["Head hits", data.headshot_hit_pct, "%"], ["Moving shots", data.moving_shot_pct, "%"], ["Risky shots", data.risky_shot_pct, "%"], ["Counter-strafe", data.counter_strafe_pct, "%"], ["First-shot accuracy", data.first_shot_accuracy_pct, "%"], ["Median aim error", data.median_aim_error, "°"], ["Median duel duration", data.median_duel_duration, "s"],
  ];
  return <>
    <div className="metric-grid match-metrics">{metrics.map(([label, value, unit]) => <div className="metric-card" key={label}><span>{label}</span><strong>{value == null ? "—" : `${fmtRatio(value, 1)}${unit}`}</strong></div>)}</div>
    <section className="content-section"><div className="section-heading"><h2>Hit placement</h2><span>{data.hits} hits / {data.shots} shots</span></div><DataTable rows={Object.entries(data.hitgroups).map(([hitgroup, count]) => ({ hitgroup, count, damage: data.damage_by_hitgroup[hitgroup] ?? 0 }))} columns={[["hitgroup", "Hitgroup"], ["count", "Hits"], ["damage", "Damage"]]} /></section>
    <section className="content-section"><div className="section-heading"><h2>Weapons</h2></div><DataTable rows={data.weapons} columns={[["weapon", "Weapon"], ["shots", "Shots"], ["hits", "Hits"], ["accuracy", "Accuracy"], ["moving", "Moving"], ["risky", "Risky"]]} /></section>
  </>;
}

function Duels({ data, demoId, player }: { data: Row[]; demoId: string; player: string }) {
  return <><div className="section-heading"><h2>Duels</h2><span>{data.length} engagements</span></div><div className="table-wrap"><table><thead><tr>{["Replay", "Round", "Result", "Opponent", "Weapon", "Distance", "First shot", "Aim error", "Duration", "Speed"].map((label) => <th key={label}>{label}</th>)}</tr></thead><tbody>{data.map((row, index) => {
    const victim = row.result === "death" ? player : String(row.opponent ?? "");
    const href = `/match/${encodeURIComponent(demoId)}/replay?round=${String(row.round)}&tick=${String(row.tick)}&victim=${encodeURIComponent(victim)}`;
    return <tr key={String(row.tick ?? index)}><td><Link className="match-open" to={href}>Watch</Link></td>{[["round", "Round"], ["result", "Result"], ["opponent_name", "Opponent"], ["weapon", "Weapon"], ["distance", "Distance"], ["first", "First shot"], ["my_err", "Aim error"], ["duration_s", "Duration"], ["my_speed", "Speed"]].map(([key]) => <td key={key}>{formatCell(key, row[key])}</td>)}</tr>;
  })}</tbody></table></div></>;
}

function Utility({ data }: { data: MatchBundle["tabs"]["utility"] }) {
  if (!data.known) return <div className="state-panel">Utility data is not available in this demo parse.</div>;
  return <><div className="section-heading"><h2>Utility usage</h2><span>{data.players.length} players</span></div><DataTable rows={data.players} columns={[["player", "Player"], ["thrown", "Thrown"], ["flash", "Flash"], ["smoke", "Smoke"], ["he", "HE"], ["molotov", "Molotov"], ["enemies_flashed", "Enemies flashed"], ["util_dmg", "Utility damage"], ["unused", "Unused"]]} /></>;
}

function MapPoints({ data }: { data: MatchBundle["tabs"]["map"] }) {
  if (!data.has_positions) return <div className="state-panel">No kill/death position data is available for this match.</div>;
  return <><div className="section-heading"><h2>{data.map ?? "Map"} · Kill locations</h2><span>{data.points.length} events</span></div><DataTable rows={data.points} columns={[["round", "Round"], ["result", "Result"], ["opponent_name", "Opponent"], ["weapon", "Weapon"], ["distance", "Distance"], ["zone", "Zone"], ["my_x", "X"], ["my_y", "Y"]]} /></>;
}

function Replay({ demoId, rounds }: { demoId: string; rounds: Row[] }) {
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
    {replay.isLoading && <div className="state-panel">Loading round timeline…</div>}
    {replay.error && <div className="state-panel state-error">{replay.error.message}</div>}
    {replay.data && <ReplayCanvas payload={replay.data} onRound={setRound} />}
  </>;
}

function DataTable({ rows, columns }: { rows: Row[]; columns: Array<[string, string]> }) {
  if (!rows.length) return <div className="empty-state">No data for this selection.</div>;
  return <div className="table-wrap"><table><thead><tr>{columns.map(([key, label]) => <th key={key}>{label}</th>)}</tr></thead><tbody>{rows.map((row, index) => <tr key={String(row.sid ?? row.tick ?? row.round ?? index)}>{columns.map(([key]) => <td key={key}>{formatCell(key, row[key])}</td>)}</tr>)}</tbody></table></div>;
}

function formatCell(key: string, value: unknown): string {
  if (value == null || value === "") return "—";
  if (typeof value === "boolean") return value ? "Yes" : "No";
  if (typeof value === "number") {
    if (key.includes("pct") || ["accuracy", "moving", "risky", "kast"].includes(key)) return fmtPct(value, 1);
    if (key.includes("duration") || key === "duration_s") return fmtSeconds(value);
    return fmtRatio(value, key === "round" || key === "kills" || key === "deaths" || key === "shots" || key === "hits" ? 0 : 2);
  }
  return String(value);
}
