import { type TablePayload } from '../../components/DataTable'

export interface Standing {
  label: string
  text: string
  /** 1 is the best of the players who have a number */
  place: number
  of: number
  /** everybody has the same number, so the place says nothing */
  level: boolean
  /** everybody on a 0-1 line, the best on the right */
  marks: Array<{ sid: string; at: number; value: number; text: string }>
}

/** Where one player stands among everybody in the match, for one table column. */
export function standing(table: TablePayload, sid: string, column: string, lower = false): Standing | null {
  const index = table.cols.findIndex((c) => c.k === column)
  if (index < 0) return null
  const known = table.rows.flatMap((row) => {
    const value = row.c[index]?.[0]
    return typeof value === 'number' && Number.isFinite(value) ? [{ sid: row.k, value, text: String(row.c[index][1]) }] : []
  })
  const mine = known.find((r) => r.sid === sid)
  if (!mine) return null
  const values = known.map((r) => r.value)
  const min = Math.min(...values)
  const span = Math.max(...values) - min
  return {
    label: table.cols[index].l,
    text: mine.text,
    place: 1 + known.filter((r) => (lower ? r.value < mine.value : r.value > mine.value)).length,
    of: known.length,
    level: !span,
    marks: known.map((r) => {
      const at = span ? (r.value - min) / span : 0.5
      return { sid: r.sid, at: lower ? 1 - at : at, value: r.value, text: r.text }
    }),
  }
}

export interface Matchup {
  name: string
  kills: number
  deaths: number
}

/** Kills and deaths of the duel rows, grouped by one of their columns (opponent, weapon). */
export function matchups(table: TablePayload, column: string): Matchup[] {
  const key = table.cols.findIndex((c) => c.k === column)
  const result = table.cols.findIndex((c) => c.k === 'result')
  if (key < 0 || result < 0) return []
  const groups = new Map<string, Matchup>()
  for (const row of table.rows) {
    const name = String(row.c[key]?.[1] ?? '')
    if (!name) continue
    const group = groups.get(name) ?? { name, kills: 0, deaths: 0 }
    if (row.c[result]?.[0] === 'kill') group.kills++
    else if (row.c[result]?.[0] === 'death') group.deaths++
    groups.set(name, group)
  }
  return [...groups.values()].sort((a, b) => b.kills + b.deaths - (a.kills + a.deaths) || a.name.localeCompare(b.name))
}

/** Kills and deaths of the map points by the place the player stood in, the busiest first. */
export function byPlace(points: Array<{ zone?: unknown; result?: unknown }>): Matchup[] {
  const groups = new Map<string, Matchup>()
  for (const point of points) {
    const name = typeof point.zone === 'string' ? point.zone : ''
    if (!name) continue
    const group = groups.get(name) ?? { name, kills: 0, deaths: 0 }
    if (point.result === 'kill') group.kills++
    else if (point.result === 'death') group.deaths++
    groups.set(name, group)
  }
  return [...groups.values()].sort((a, b) => b.kills + b.deaths - (a.kills + a.deaths) || a.name.localeCompare(b.name))
}
