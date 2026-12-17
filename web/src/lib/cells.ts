import { fmtPct, fmtRatio, fmtSeconds } from './fmt'
import type { Translate } from './i18n'

/** Display rules for plain API rows (tables that are not in ui/tables.toml). */

const PCT = new Set([
  'accuracy',
  'kast',
  'win_rate',
  'hs_pct',
  'open_win_pct',
  'wr',
  'first_acc',
  'onhead',
  'cs_pct',
  'moving',
  'risky',
  'share',
  'kills_pct',
])
const INT = new Set([
  'adr',
  'thrown',
  'shots',
  'hits',
  'n',
  'duels',
  'wins',
  'round',
  'rounds',
  'kills',
  'deaths',
  'count',
  'damage',
  'traded',
  'distance',
  'team_flashed',
  'enemies_flashed',
  'unused_per_death',
  'enemy_blind_s',
  'util_dmg',
])

export function isPct(key: string): boolean {
  return key.includes('pct') || PCT.has(key)
}

export function fmtMetric(key: string, value: number): string {
  if (isPct(key)) return fmtPct(value, 1)
  if (key.includes('duration') || key.startsWith('dur_')) return fmtSeconds(value)
  return fmtRatio(value, INT.has(key) ? 0 : 2)
}

const RESULT: Record<string, [string, string]> = {
  win: ['result_win', 'Win'],
  loss: ['result_loss', 'Loss'],
  tie: ['result_tie', 'Tie'],
  kill: ['res_kill', 'Kill'],
  death: ['res_death', 'Death'],
}

/** "de_dust2" -> "Dust2" (an unknown or workshop map keeps its own name). */
export function prettyMap(map: unknown): string {
  if (typeof map !== 'string' || !map) return '—'
  const name = map.replace(/^(de|cs|ar|dz|gd)_/, '').replaceAll('_', ' ')
  return name.charAt(0).toUpperCase() + name.slice(1)
}

/** Enum values the API sends as keys, with their translation keys. */
const ENUMS: Record<string, Record<string, [string, string]>> = {
  band: { close: ['flt_dist_close', 'Close <500'], mid: ['flt_dist_mid', 'Mid 500–1500'], long: ['flt_dist_long', 'Long >1500'] },
  type: { opening: ['flt_opening', 'Opening'], trades: ['flt_trades', 'Trades'], other: ['flt_other', 'Other'] },
  case: { me: ['first_me', 'Me'], opp: ['first_opponent', 'Opponent'], simultaneous: ['first_simultaneous', 'Same tick'] },
  cause: {
    blinded: ['dc_cause_blinded', 'Blinded/slowed'],
    opponent_first: ['dc_cause_opponent_first', 'Opponent shot first'],
    bad_aim: ['dc_cause_bad_aim', 'Aim (aim error)'],
    moving: ['dc_cause_moving', 'Fired moving'],
    spray: ['dc_cause_spray', 'Lost the spray/choice'],
    lowconf: ['dc_cause_lowconf', 'Low confidence/other'],
  },
}
const ERR_BIN: Record<string, string> = { e1: '< 1°', e13: '1–3°', e36: '3–6°', e6: '> 6°' }

export function enumLabel(key: string, value: string, t: Translate): string {
  const known = ENUMS[key]?.[value]
  if (known) return t(...known)
  if (key === 'zone' || key === 'hitgroup') return t(`hg_${value}`, value)
  if (key === 'bin' && ERR_BIN[value]) return ERR_BIN[value]
  if (key === 'map') return prettyMap(value)
  return value
}

export function formatCell(key: string, value: unknown, t: Translate): string {
  if (value == null || value === '') return '—'
  if (typeof value === 'string' && key !== 'result' && key !== 'weapon') {
    const label = enumLabel(key, value, t)
    if (label !== value) return label
  }
  if (key === 'played_at' && typeof value === 'string') return value.slice(0, 10)
  if (key === 'score' && Array.isArray(value) && value.length === 2) return `${value[0]} : ${value[1]}`
  if (typeof value === 'boolean') return value ? t('yes', 'Yes') : t('no', 'No')
  if (typeof value === 'number') return Number.isFinite(value) ? fmtMetric(key, value) : '—'
  if (key === 'result' && typeof value === 'string' && RESULT[value]) return t(...RESULT[value])
  if ((key === 'team' || key === 'side') && (value === 'CT' || value === 'T')) return t(value === 'CT' ? 'side_ct' : 'side_t', value)
  if (key === 'weapon' && typeof value === 'string') return t(`weapon_${value.replace(/^weapon_/, '')}`, value)
  if (Array.isArray(value)) return value.length ? `${value.length} ${t('items', 'items')}` : '—'
  if (typeof value === 'object') return t('details', 'Details')
  return String(value)
}

const LABEL_KEYS: Record<string, string> = {
  rating: 'col_rating',
  kd: 'm_kd',
  adr: 'col_adr',
  kast: 'col_kast',
  win_rate: 'dash_win_rate',
  aim_err: 'm_err',
  first_acc: 'm_first_acc',
  accuracy: 'm_acc',
  onhead: 'm_onhead',
  cs_pct: 'm_cs',
  weapon: 'col_weapon',
  map: 'col_mmap',
  result: 'col_result',
  round: 'col_round',
  shots: 'col_shots',
  hits: 'col_hits',
  deaths: 'col_deaths',
  kills: 'col_kills',
  n: 'duel_count',
  duels: 'duel_count',
  wr: 'win_rate',
  hs_pct: 'headshots',
  open_win_pct: 'opening_win_rate',
  err_med: 'median_error',
  dur_med: 'median_duration',
  kills_pct: 'kill_share',
  traded: 'trades',
  enemies_flashed: 'enemies_flashed',
  util_dmg: 'utility_damage',
  team_util_dmg: 'utility_damage',
  thrown: 'ut_total',
  flash: 'ut_kind_flash',
  smoke: 'ut_kind_smoke',
  he: 'ut_kind_he',
  molotov: 'ut_kind_molotov',
  decoy: 'ut_kind_decoy',
  played_at: 'date',
  score: 'score',
  rounds: 'module_rounds',
}

export function metricLabel(key: string, t: Translate): string {
  const fallback = key.replaceAll('_', ' ').replace(/\b\w/g, (letter) => letter.toUpperCase())
  return LABEL_KEYS[key] ? t(LABEL_KEYS[key], fallback) : fallback
}

export const finite = (value: unknown): number | null => (typeof value === 'number' && Number.isFinite(value) ? value : null)
