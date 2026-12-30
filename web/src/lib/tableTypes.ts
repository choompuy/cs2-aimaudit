import type { GradeThresholds } from './grading'

/** Column metadata shared by the table renderer and its settings UI. */
export interface TableColumn {
  k: string
  l: string
  /** num | text | badge | icon | rating */
  t: string
  /** has a background bar */
  b: boolean
  /** bar / badge tone */
  tn: string
  /** header tooltip */
  h: string
  /** first click sorts asc or desc */
  f: 'asc' | 'desc'
  /** sticky (pinned while scrolling sideways) */
  s: boolean
  /** icon cell also shows the name */
  n: boolean
  /** kill / death mark inside the badge */
  mk: boolean
  /** least width, rem (0: none) */
  mw: number
  /** part of the compact (Basic) view */
  bs: boolean
  /** Raw-value thresholds from the table schema / editable benchmarks. */
  g?: GradeThresholds | null
}

export interface ColumnPreferences {
  visible: string[]
  order: string[]
}
