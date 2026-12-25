import { type PartsTable } from './model'

/** What two teams are compared on: column, whether it adds up (else it is averaged), digits, unit. */
export const COMPARED = [
  ['rating', false, 2, ''],
  ['kills', true, 0, ''],
  ['deaths', true, 0, ''],
  ['adr', false, 0, ''],
  ['kast', false, 0, '%'],
  ['accuracy', false, 1, '%'],
] as const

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
