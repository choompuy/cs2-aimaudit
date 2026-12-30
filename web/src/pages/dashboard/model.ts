import { type DashboardBundle } from '../../lib/api'
import { type Benchmark } from '../../lib/stats'

export interface TrendRow {
  value: number | null
  demo_id: string
  map: string
  date: string
  result: string
  score: [number, number] | null
}

export interface MapRow {
  map: string
  n: number
  win_rate: number | null
  rating: number | null
  adr: number | null
  kd: number | null
}

export interface WeaponRow {
  weapon: string
  duels: number
  kd: number | null
  accuracy: number | null
}

export type Radar = Record<'aim' | 'utility' | 'opening' | 'trades' | 'clutch' | 'movement', number | null>

export interface DashboardData extends DashboardBundle {
  data?: Record<string, unknown> & { radar?: { cur?: Radar; prev?: Radar | null } }
  by_map?: MapRow[]
  by_weapon?: WeaponRow[]
  weapon_icons?: Record<string, string>
}

export type Summary = NonNullable<DashboardData['summary']>

export interface Metric {
  id: string
  bench: string
  key: string
  fallback: string
  digits: number
  unit?: string
  best?: 'low'
}

export const METRICS: Metric[] = [
  { id: 'rating', bench: 'rating', key: 'dash_rating', fallback: 'Rating', digits: 2 },
  { id: 'kd', bench: 'kd', key: 'm_kd', fallback: 'K/D', digits: 2 },
  { id: 'adr', bench: 'adr', key: 'col_adr', fallback: 'ADR', digits: 0 },
  { id: 'kast', bench: 'kast_pct', key: 'dash_kast', fallback: 'KAST', digits: 0, unit: '%' },
  { id: 'win_rate', bench: 'win_rate', key: 'dash_win_rate', fallback: 'Win rate', digits: 0, unit: '%' },
  { id: 'hs_pct', bench: 'hs_kills_pct', key: 'dash_hs_kills', fallback: 'Headshot kills', digits: 0, unit: '%' },
  { id: 'accuracy', bench: 'accuracy_pct', key: 'col_accuracy', fallback: 'Accuracy', digits: 1, unit: '%' },
  { id: 'first_acc', bench: 'first_acc_pct', key: 'dash_first_acc', fallback: '1st-shot accuracy', digits: 1, unit: '%' },
  { id: 'aim_err', bench: 'aim_err_deg', key: 'dash_aim_err', fallback: 'Aim error', digits: 2, unit: '°', best: 'low' },
  { id: 'open_win_pct', bench: 'open_wr_pct', key: 'opening_win_rate', fallback: 'Opening win rate', digits: 0, unit: '%' },
]

export const formatMetric = (value: number | null | undefined, { digits, unit = '' }: Metric): string =>
  value == null || !Number.isFinite(value) ? '—' : `${value.toFixed(digits)}${unit}`

export const benchmarkOf = (data: DashboardData, metric: Metric): Benchmark | undefined =>
  data.benchmarks?.metrics?.[metric.bench] as Benchmark | undefined
