import { useSearchParams } from "react-router-dom";

export function DashboardControls({ players = {}, maps = [], weapons = [], selectedPlayer = "", classes = [] }: { players?: Record<string, string>; maps?: string[]; weapons?: string[]; selectedPlayer?: string; classes?: string[] }) {
  const [params, setParams] = useSearchParams();
  const period = params.get("period") ?? "all";
  const player = params.get("player") ?? "";
  const update = (key: string, value: string) => {
    const next = new URLSearchParams(params);
    if (!value || value === "all" || value === "All") next.delete(key); else next.set(key, value);
    setParams(next, { replace: true });
  };
  const updateMany = (key: string, values: string[]) => {
    const next = new URLSearchParams(params);
    next.delete(key);
    values.forEach((value) => next.append(key, value));
    setParams(next, { replace: true });
  };
  const activeFilters = ["side", "maps", "weapons", "classes", "duel_type", "distance_min", "distance_max", "date_from", "date_to", "last_n"].filter((key) => params.has(key) && params.get(key) !== "all" && params.get(key) !== "All").length;
  const selectedMaps = params.getAll("maps");
  const selectedWeapons = params.getAll("weapons");
  const selectedClasses = params.getAll("classes");

  return <div className="dashboard-controls">
    <select aria-label="Player" value={player || selectedPlayer || Object.keys(players)[0] || ""} onChange={(event) => update("player", event.target.value)}>
      {selectedPlayer && !players[selectedPlayer] && <option value={selectedPlayer}>{selectedPlayer}</option>}{Object.entries(players).map(([id, name]) => <option key={id} value={id}>{name}</option>)}
    </select>
    <div className="period-switch" aria-label="Date range">
      {(["7d", "30d", "90d", "all"] as const).map((value) => <button key={value} className={period === value ? "selected" : ""} onClick={() => update("period", value)}>{value === "all" ? "All time" : value}</button>)}
    </div>
    <details className="filter-popover">
      <summary>Filters{activeFilters ? ` (${activeFilters})` : ""}</summary>
      <div className="filter-panel">
        <label>Side<select value={params.get("side") ?? "All"} onChange={(event) => update("side", event.target.value)}><option>All</option><option>CT</option><option>T</option></select></label>
        <label>Map<select multiple size={Math.min(Math.max(maps.length, 2), 5)} value={selectedMaps} onChange={(event) => updateMany("maps", Array.from(event.target.selectedOptions, (option) => option.value))}>{maps.map((map) => <option key={map} value={map}>{map}</option>)}</select></label>
        <label>Weapon<select multiple size={Math.min(Math.max(weapons.length, 2), 6)} value={selectedWeapons} onChange={(event) => updateMany("weapons", Array.from(event.target.selectedOptions, (option) => option.value))}>{weapons.map((weapon) => <option key={weapon} value={weapon}>{weapon}</option>)}</select></label>
        <label>Weapon class<select multiple size={4} value={selectedClasses} onChange={(event) => updateMany("classes", Array.from(event.target.selectedOptions, (option) => option.value))}>{classes.map((value) => <option key={value} value={value}>{value}</option>)}</select></label>
        <label>Duel type<select value={params.get("duel_type") ?? "all"} onChange={(event) => update("duel_type", event.target.value)}><option value="all">All</option><option value="opening">Opening</option><option value="trades">Trades</option><option value="other">Other</option></select></label>
        <div className="filter-dates"><label>From<input type="date" value={params.get("date_from") ?? ""} onChange={(event) => setDate("date_from", event.target.value)} /></label><label>To<input type="date" value={params.get("date_to") ?? ""} onChange={(event) => setDate("date_to", event.target.value)} /></label></div>
        <div className="filter-distance"><label>Min distance<input type="number" min="0" step="50" placeholder="Min" value={params.get("distance_min") ?? ""} onChange={(event) => update("distance_min", event.target.value)} /></label><label>Max distance<input type="number" min="0" step="50" placeholder="Max" value={params.get("distance_max") ?? ""} onChange={(event) => update("distance_max", event.target.value)} /></label></div>
        <button className="filter-reset" onClick={() => setParams(new URLSearchParams(player ? { player } : {}), { replace: true })}>Reset filters</button>
      </div>
    </details>
  </div>;

  function setDate(key: string, value: string) {
    const next = new URLSearchParams(params);
    if (value) next.set(key, value); else next.delete(key);
    if (next.has("date_from") && next.has("date_to")) next.set("period", "dates");
    else if (next.get("period") === "dates") next.set("period", "all");
    setParams(next, { replace: true });
  }
}
