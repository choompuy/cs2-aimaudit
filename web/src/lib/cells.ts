import { fmtPct, fmtRatio, fmtSeconds } from "./fmt";
import type { Translate } from "./i18n";

/** Display rules for plain API rows (tables that are not in ui/tables.toml). */

const PCT = new Set(["accuracy", "kast", "win_rate", "hs_pct", "open_win_pct", "wr", "first_acc", "onhead", "cs_pct", "moving", "risky", "share", "kills_pct"]);
const INT = new Set(["adr", "thrown", "shots", "hits", "n", "duels", "wins", "round", "rounds", "kills", "deaths", "count", "damage", "traded"]);

export function isPct(key: string): boolean {
  return key.includes("pct") || PCT.has(key);
}

export function fmtMetric(key: string, value: number): string {
  if (isPct(key)) return fmtPct(value, 1);
  if (key.includes("duration") || key.startsWith("dur_")) return fmtSeconds(value);
  return fmtRatio(value, INT.has(key) ? 0 : 2);
}

const RESULT: Record<string, [string, string]> = {
  win: ["result_win", "Win"], loss: ["result_loss", "Loss"], tie: ["result_tie", "Tie"],
  kill: ["res_kill", "Kill"], death: ["res_death", "Death"],
};

export function formatCell(key: string, value: unknown, t: Translate): string {
  if (value == null || value === "") return "—";
  if (typeof value === "boolean") return value ? t("yes", "Yes") : t("no", "No");
  if (typeof value === "number") return Number.isFinite(value) ? fmtMetric(key, value) : "—";
  if (key === "result" && typeof value === "string" && RESULT[value]) return t(...RESULT[value]);
  if ((key === "team" || key === "side") && (value === "CT" || value === "T")) return t(value === "CT" ? "side_ct" : "side_t", value);
  if (key === "weapon" && typeof value === "string") return t(`weapon_${value.replace(/^weapon_/, "")}`, value);
  if (Array.isArray(value)) return value.length ? `${value.length} ${t("items", "items")}` : "—";
  if (typeof value === "object") return t("details", "Details");
  return String(value);
}

const LABEL_KEYS: Record<string, string> = {
  rating: "col_rating", kd: "m_kd", adr: "col_adr", kast: "col_kast", win_rate: "dash_win_rate", aim_err: "m_err",
  first_acc: "m_first_acc", accuracy: "m_acc", onhead: "m_onhead", cs_pct: "m_cs", weapon: "col_weapon", map: "col_mmap",
  result: "col_result", round: "col_round", shots: "col_shots", hits: "col_hits", deaths: "col_deaths", kills: "col_kills",
  n: "duel_count", duels: "duel_count", wr: "win_rate", hs_pct: "headshots", open_win_pct: "opening_win_rate",
  err_med: "median_error", dur_med: "median_duration", kills_pct: "kill_share", traded: "trades",
  enemies_flashed: "enemies_flashed", util_dmg: "utility_damage", team_util_dmg: "utility_damage", thrown: "ut_total",
  flash: "ut_kind_flash", smoke: "ut_kind_smoke", he: "ut_kind_he", molotov: "ut_kind_molotov", decoy: "ut_kind_decoy",
  played_at: "date", score: "score", rounds: "module_rounds",
};

export function metricLabel(key: string, t: Translate): string {
  const fallback = key.replaceAll("_", " ").replace(/\b\w/g, (letter) => letter.toUpperCase());
  return LABEL_KEYS[key] ? t(LABEL_KEYS[key], fallback) : fallback;
}

export const finite = (value: unknown): number | null => (typeof value === "number" && Number.isFinite(value) ? value : null);
