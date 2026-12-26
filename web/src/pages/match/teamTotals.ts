import { type PartsTable } from './model'

/** Column, whether it adds up (else it is averaged), digits, unit. */
export type Compared = readonly [string, boolean, number, string]

/** What two teams are compared on. */
export const COMPARED: ReadonlyArray<Compared> = [
  ['rating', false, 2, ''],
  ['kills', true, 0, ''],
  ['deaths', true, 0, ''],
  ['adr', false, 0, ''],
  ['kast', false, 0, '%'],
  ['accuracy', false, 1, '%'],
]

export const COMPARED_UTILITY: ReadonlyArray<Compared> = [
  ['u_thrown', true, 0, ''],
  ['u_flash', true, 0, ''],
  ['u_ef', true, 0, ''],
  ['u_blind', true, 1, ' s'],
  ['u_he_dmg', true, 0, ''],
  ['u_fire_dmg', true, 0, ''],
]

/** Each team's number for a column, over the players who have one. */
export function teamValue(table: PartsTable, rows: number[], column: string, sum: boolean): number | null {
  const index = table.cols.findIndex((c) => c.k === column)
  const values = rows.flatMap((i) => {
    const raw = table.rows[i]?.c[index]?.[0]
    return typeof raw === 'number' && Number.isFinite(raw) ? [raw] : []
  })
  if (!values.length) return null
  const total = values.reduce((a, b) => a + b, 0)
  return sum ? total : total / values.length
}
