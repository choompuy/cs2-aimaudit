/** Pure helpers behind the stat tiles and charts. Benchmarks come from benchmarks.json:
    bands are [great, ok, weak], `best` says which direction is good. */
export interface Benchmark {
  best: 'high' | 'low'
  bands: [number, number, number]
}

export type Grade = 'excellent' | 'good' | 'normal' | 'poor'

export const isNumber = (v: unknown): v is number => typeof v === 'number' && Number.isFinite(v)

export function gradeOf(value: number, { best, bands }: Benchmark): Grade {
  const sign = best === 'low' ? -1 : 1
  const [great, ok, weak] = bands.map((b) => b * sign)
  const v = value * sign
  return v >= great ? 'excellent' : v >= ok ? 'good' : v >= weak ? 'normal' : 'poor'
}

/** Where the value sits on a scale of four equal zones (poor … excellent), 0-100. */
export function scalePosition(value: number, { best, bands }: Benchmark): number {
  const sign = best === 'low' ? -1 : 1
  const [great, ok, weak] = bands.map((b) => b * sign)
  const anchors = [weak - (ok - weak), weak, ok, great, great + (great - ok)]
  const v = value * sign
  if (v <= anchors[0]) return 0
  for (let zone = 0; zone < 4; zone++) {
    const [from, to] = [anchors[zone], anchors[zone + 1]]
    if (v <= to) return 25 * (zone + (to > from ? (v - from) / (to - from) : 1))
  }
  return 100
}

/** A change worth colouring: at least a quarter of the step between "ok" and "great". */
export function isNotable(delta: number, benchmark?: Benchmark): boolean {
  if (!benchmark) return delta !== 0
  const [great, ok] = benchmark.bands
  return Math.abs(delta) >= Math.abs(great - ok) / 4
}

/** Least-squares line through the known values, at every index. */
export function linearTrend(values: Array<number | null | undefined>): Array<number | null> {
  const points = values.flatMap((y, x) => (isNumber(y) ? [[x, y]] : []))
  if (points.length < 2) return values.map(() => null)
  const meanX = points.reduce((sum, [x]) => sum + x, 0) / points.length
  const meanY = points.reduce((sum, [, y]) => sum + y, 0) / points.length
  const spread = points.reduce((sum, [x]) => sum + (x - meanX) ** 2, 0)
  const slope = points.reduce((sum, [x, y]) => sum + (x - meanX) * (y - meanY), 0) / spread
  return values.map((_, x) => meanY + slope * (x - meanX))
}

export function median(values: number[]): number | null {
  if (!values.length) return null
  const sorted = [...values].sort((a, b) => a - b)
  const middle = sorted.length >> 1
  return sorted.length % 2 ? sorted[middle] : (sorted[middle - 1] + sorted[middle]) / 2
}

/** Counts per equal-width bin over [0, max); the last bin takes everything above. */
export function histogram(values: number[], step: number, max: number): Array<{ from: number; count: number }> {
  const bins = Array.from({ length: Math.round(max / step) }, (_, i) => ({ from: Number((i * step).toFixed(4)), count: 0 }))
  for (const v of values) bins[Math.max(0, Math.min(bins.length - 1, Math.floor(v / step + 1e-9)))].count++
  return bins
}
