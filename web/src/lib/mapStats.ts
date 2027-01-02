/** The per-map page's arithmetic, kept pure so vitest can pin it down.
 *  A "point" is one duel row of /api/dashboard/maps/positions: an open record,
 *  every field read defensively. */

export type MapPointRow = Record<string, unknown>

export interface PlaceThresholds {
  cs_speed: number
  iso_zone: number
  err_bad_deg: number
  place_min_n: number
}

export type PlaceVerdict = 'problem' | 'good' | 'even' | 'low'

export interface PlaceStat {
  name: string
  /** duels fought there */
  n: number
  kills: number
  deaths: number
  /** share of duels won, null when there were none */
  p: number | null
  /** the same share over the whole map, the yardstick every place is judged by */
  p0: number | null
  /** Wilson interval of p at 80% (z = 1.2816) */
  lo: number | null
  hi: number | null
  verdict: PlaceVerdict
  /** deaths above what the map average would predict: the problem ranking key */
  excessDeaths: number
}

const num = (v: unknown): number | null => (typeof v === 'number' && Number.isFinite(v) ? v : null)
const str = (v: unknown): string => (typeof v === 'string' ? v : '')

/** Kills over decided duels; null when nothing was decided. */
export function winShare(points: MapPointRow[]): number | null {
  let kills = 0
  let total = 0
  for (const p of points) {
    if (p.result === 'kill') {
      kills++
      total++
    } else if (p.result === 'death') {
      total++
    }
  }
  return total ? kills / total : null
}

/** Wilson score interval for a share, z = 1.2816 (about 80%). */
export function wilson(kills: number, n: number, z = 1.2816): [number, number] | null {
  if (n <= 0) return null
  const p = kills / n
  const z2 = z * z
  const denom = 1 + z2 / n
  const centre = (p + z2 / (2 * n)) / denom
  const margin = (z * Math.sqrt((p * (1 - p)) / n + z2 / (4 * n * n))) / denom
  return [Math.max(0, centre - margin), Math.min(1, centre + margin)]
}

/** Per-place record over the filtered points, judged against the map's own win share. */
export function placeStats(points: MapPointRow[], thresholds: PlaceThresholds): PlaceStat[] {
  const p0 = winShare(points)
  const groups = new Map<string, MapPointRow[]>()
  for (const point of points) {
    const name = str(point.zone) || str(point.place)
    if (!name) continue
    const list = groups.get(name) ?? []
    list.push(point)
    groups.set(name, list)
  }
  const stats: PlaceStat[] = []
  for (const [name, list] of groups) {
    let kills = 0
    let deaths = 0
    for (const p of list) {
      if (p.result === 'kill') kills++
      else if (p.result === 'death') deaths++
    }
    const n = kills + deaths
    const p = n ? kills / n : null
    const ci = wilson(kills, n)
    let verdict: PlaceVerdict = 'even'
    if (n < thresholds.place_min_n || p0 == null || p == null) verdict = 'low'
    else if (ci && ci[1] < p0) verdict = 'problem'
    else if (ci && ci[0] > p0) verdict = 'good'
    stats.push({
      name,
      n,
      kills,
      deaths,
      p,
      p0,
      lo: ci?.[0] ?? null,
      hi: ci?.[1] ?? null,
      verdict,
      excessDeaths: p0 == null ? 0 : deaths - n * (1 - p0),
    })
  }
  return stats.sort((a, b) => b.n - a.n || a.name.localeCompare(b.name))
}

/** The worst places first: most deaths above the map expectation. */
export function problemPlaces(stats: PlaceStat[], limit = 3): PlaceStat[] {
  return stats
    .filter((s) => s.verdict === 'problem')
    .sort((a, b) => b.excessDeaths - a.excessDeaths || b.n - a.n)
    .slice(0, limit)
}

/** The best places first: most wins above the map expectation. */
export function strongPlaces(stats: PlaceStat[], limit = 3): PlaceStat[] {
  return stats
    .filter((s) => s.verdict === 'good')
    .sort((a, b) => b.kills - b.n * (b.p0 ?? 0) - (a.kills - a.n * (a.p0 ?? 0)) || b.n - a.n)
    .slice(0, limit)
}

export type DeathReason = 'first' | 'flashed' | 'speed' | 'alone' | 'untraded' | 'aim'

const REASON_MIN_DEATHS = 3
const REASON_MIN_LIFT = 0.1 // 10 percentage points over the map share

interface ReasonSpec {
  key: DeathReason
  test: (p: MapPointRow, th: PlaceThresholds) => boolean
}

const REASONS: ReasonSpec[] = [
  { key: 'first', test: (p) => p.first === 'opp' }, // the duel rows say 'opp', not 'opponent'
  { key: 'flashed', test: (p) => Boolean(p.flashed) },
  { key: 'speed', test: (p, th) => (num(p.speed) ?? 0) > th.cs_speed },
  { key: 'alone', test: (p, th) => (num(p.nearest_mate) ?? 0) > th.iso_zone },
  { key: 'untraded', test: (p) => p.result === 'death' && p.traded === false },
  { key: 'aim', test: (p, th) => (num(p.aim_err) ?? 0) > th.err_bad_deg },
]

/** Why the deaths in one place stand out: a reason counts when its share of the
 *  place's deaths beats the share over all map deaths by 10 points, with at
 *  least three deaths in the place. At most two reasons, strongest lift first. */
export function deathReasons(placePoints: MapPointRow[], allPoints: MapPointRow[], thresholds: PlaceThresholds): DeathReason[] {
  const deaths = (list: MapPointRow[]) => list.filter((p) => p.result === 'death')
  const placeDeaths = deaths(placePoints)
  const allDeaths = deaths(allPoints)
  if (placeDeaths.length < REASON_MIN_DEATHS || !allDeaths.length) return []
  const scored = REASONS.map((spec) => {
    const inPlace = placeDeaths.filter((p) => spec.test(p, thresholds)).length / placeDeaths.length
    const overall = allDeaths.filter((p) => spec.test(p, thresholds)).length / allDeaths.length
    return { key: spec.key, lift: inPlace - overall }
  })
    .filter((r) => r.lift >= REASON_MIN_LIFT)
    .sort((a, b) => b.lift - a.lift)
  return scored.slice(0, 2).map((r) => r.key)
}

/** The map's matches split in two by date: which demo ids belong to the older half. */
export function olderHalf(matches: Array<{ demo_id?: unknown; date?: unknown }>): Set<string> {
  const dated = matches
    .map((m) => ({ id: str(m.demo_id), date: str(m.date) }))
    .filter((m) => m.id && m.date)
    .sort((a, b) => a.date.localeCompare(b.date))
  const half = new Set(dated.slice(0, Math.floor(dated.length / 2)).map((m) => m.id))
  return half
}

const MIN_HALF_N = 4
const MIN_DELTA = 0.15 // 15 percentage points

/** Win-rate change of one place between the older and newer half of the sample,
 *  in percentage points; null when either half is too thin or the move is small. */
export function placeTrend(placePoints: MapPointRow[], oldIds: Set<string>): number | null {
  const split = (list: MapPointRow[]) => {
    let kills = 0
    let total = 0
    for (const p of list) {
      if (p.result === 'kill') {
        kills++
        total++
      } else if (p.result === 'death') {
        total++
      }
    }
    return { kills, total }
  }
  const older = split(placePoints.filter((p) => oldIds.has(str(p.demo_id))))
  const newer = split(placePoints.filter((p) => !oldIds.has(str(p.demo_id))))
  if (older.total < MIN_HALF_N || newer.total < MIN_HALF_N) return null
  const delta = newer.kills / newer.total - older.kills / older.total
  return Math.abs(delta) >= MIN_DELTA ? delta * 100 : null
}

/** Body-zone hit totals of the points' `hits` / `taken` maps for HitDistribution. */
export function hitGroups(points: MapPointRow[], field: 'hits' | 'taken'): Array<{ zone: string; hits: number; damage: number; share: number }> {
  const totals = new Map<string, { hits: number; damage: number }>()
  let allHits = 0
  for (const point of points) {
    const groups = point[field]
    if (!groups || typeof groups !== 'object') continue
    for (const [zone, cell] of Object.entries(groups as Record<string, unknown>)) {
      if (!Array.isArray(cell)) continue
      const hits = num(cell[0]) ?? 0
      const damage = num(cell[1]) ?? 0
      if (!hits && !damage) continue
      const entry = totals.get(zone) ?? { hits: 0, damage: 0 }
      entry.hits += hits
      entry.damage += damage
      totals.set(zone, entry)
      allHits += hits
    }
  }
  return [...totals.entries()]
    .map(([zone, v]) => ({ zone, hits: v.hits, damage: v.damage, share: allHits ? (v.hits / allHits) * 100 : 0 }))
    .sort((a, b) => b.hits - a.hits)
}

/** The fields a duel needs to be watchable in its match's replay. */
export function replayGo(point: MapPointRow, playerSid: string | null): { round: number; tick: number; victim: string } | null {
  const demoId = str(point.demo_id)
  const tick = num(point.tick)
  if (!demoId || tick == null) return null
  const victim = point.result === 'death' ? (playerSid ?? '') : str(point.opponent)
  return { round: num(point.round) ?? 1, tick, victim }
}
