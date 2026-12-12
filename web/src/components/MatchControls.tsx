import { useSearchParams } from "react-router-dom";

const keys = ["side", "round_from", "round_to", "weapons", "classes", "results", "distance_min", "distance_max"];

export function MatchControls({ rounds, weapons, classes }: { rounds: number; weapons: string[]; classes: string[] }) {
  const [params, setParams] = useSearchParams();
  const update = (key: string, value: string) => {
    const next = new URLSearchParams(params);
    if (!value || value === "All") next.delete(key); else next.set(key, value);
    setParams(next, { replace: true });
  };
  const updateMany = (key: string, values: string[]) => {
    const next = new URLSearchParams(params);
    next.delete(key);
    values.forEach((value) => next.append(key, value));
    setParams(next, { replace: true });
  };
  const updateRound = (key: "round_from" | "round_to", value: string) => {
    const next = new URLSearchParams(params);
    if (!value) next.delete(key); else next.set(key, value);
    if (key === "round_from" && value && !next.has("round_to")) next.set("round_to", String(rounds));
    if (key === "round_to" && value && !next.has("round_from")) next.set("round_from", "1");
    if (!next.has("round_from") || !next.has("round_to")) { next.delete("round_from"); next.delete("round_to"); }
    setParams(next, { replace: true });
  };
  const count = keys.filter((key) => params.has(key)).length;
  return <details className="filter-popover match-filter-popover">
    <summary>Filters{count ? ` (${count})` : ""}</summary>
    <div className="filter-panel match-filter-panel">
      <label>Side<select value={params.get("side") ?? "All"} onChange={(event) => update("side", event.target.value)}><option>All</option><option>CT</option><option>T</option></select></label>
      <div className="filter-distance"><label>Round from<input type="number" min="1" max={rounds} value={params.get("round_from") ?? ""} onChange={(event) => updateRound("round_from", event.target.value)} /></label><label>Round to<input type="number" min="1" max={rounds} value={params.get("round_to") ?? ""} onChange={(event) => updateRound("round_to", event.target.value)} /></label></div>
      <label>Weapon<select multiple size={5} value={params.getAll("weapons")} onChange={(event) => updateMany("weapons", Array.from(event.target.selectedOptions, (option) => option.value))}>{weapons.map((weapon) => <option key={weapon} value={weapon}>{weapon}</option>)}</select></label>
      <label>Weapon class<select multiple size={4} value={params.getAll("classes")} onChange={(event) => updateMany("classes", Array.from(event.target.selectedOptions, (option) => option.value))}>{classes.map((value) => <option key={value} value={value}>{value}</option>)}</select></label>
      <label>Result<select multiple size={2} value={params.getAll("results")} onChange={(event) => updateMany("results", Array.from(event.target.selectedOptions, (option) => option.value))}><option value="kill">Kill</option><option value="death">Death</option></select></label>
      <div className="filter-distance"><label>Min distance<input type="number" min="0" step="50" value={params.get("distance_min") ?? ""} onChange={(event) => update("distance_min", event.target.value)} /></label><label>Max distance<input type="number" min="0" step="50" value={params.get("distance_max") ?? ""} onChange={(event) => update("distance_max", event.target.value)} /></label></div>
      <button className="filter-reset" onClick={() => { const next = new URLSearchParams(params); keys.forEach((key) => next.delete(key)); setParams(next, { replace: true }); }}>Reset filters</button>
    </div>
  </details>;
}
