import { finiteOrNull } from './mapParts'
import { type MapPoint, type MapViewData } from './types'

export type MarkerRole = 'player' | 'opponent' | 'duel'

export function zoneStats(points: MapPoint[]) {
  const groups = new Map<string, { name: string; kills: number; deaths: number; n: number; x: number; y: number; positioned: number }>()
  for (const point of points) {
    if (typeof point.zone !== 'string' || !point.zone.trim()) continue
    const z = groups.get(point.zone) ?? { name: point.zone, kills: 0, deaths: 0, n: 0, x: 0, y: 0, positioned: 0 }
    z.n++
    if (point.result === 'kill') z.kills++
    if (point.result === 'death') z.deaths++
    const x = finiteOrNull(point.my_px),
      y = finiteOrNull(point.my_py)
    if (x != null && y != null) {
      z.x += x
      z.y += y
      z.positioned++
    }
    groups.set(z.name, z)
  }
  return [...groups.values()]
    .sort((a, b) => b.n - a.n)
    .map((z) => ({
      ...z,
      x: z.positioned ? z.x / z.positioned : 0,
      y: z.positioned ? z.y / z.positioned : 0,
      share: points.length ? (100 * z.n) / points.length : 0,
    }))
}

// the radar image, or a plain grid when no calibrated image is installed
export function RadarBackground({ data }: { data: MapViewData }) {
  return (
    <>
      {data.radar_uri ? (
        <image href={data.radar_uri} x="0" y="0" width={data.radar_size} height={data.radar_size} preserveAspectRatio="none" />
      ) : (
        <>
          <defs>
            <pattern id="radar-grid" width="100" height="100" patternUnits="userSpaceOnUse">
              <path d="M 100 0 L 0 0 0 100" fill="none" className="radar-grid-line" />
            </pattern>
          </defs>
          <rect width="100%" height="100%" fill="var(--surface-2)" />
          <rect width="100%" height="100%" fill="url(#radar-grid)" />
        </>
      )}
    </>
  )
}

export function PointMarkers({
  points,
  data,
  level,
  lines,
  active,
  picked,
  onHover,
  onPick,
}: {
  points: MapPoint[]
  data: MapViewData
  level: 'upper' | 'lower'
  lines: boolean
  active: MapPoint | null
  picked: MapPoint | null
  onHover: (point: MapPoint | null, role: MarkerRole, element: SVGElement) => void
  onPick: (point: MapPoint) => void
}) {
  const pickKey = (e: { key: string; preventDefault: () => void }, point: MapPoint) => {
    if (e.key === 'Enter' || e.key === ' ') {
      e.preventDefault()
      onPick(point)
    }
  }
  return (
    <>
      {points.map((point, index) => {
        const lower = level === 'lower'
        const myOn = !data.has_lower || Boolean(point.my_lower) === lower
        const oppOn = !data.has_lower || Boolean(point.opp_lower) === lower
        const color = point.result === 'kill' ? 'var(--positive)' : 'var(--negative)'
        const marked = active === point || picked === point
        const dim = (active || picked) && !marked
        const mx = finiteOrNull(point.my_px),
          my = finiteOrNull(point.my_py),
          ox = finiteOrNull(point.opp_px),
          oy = finiteOrNull(point.opp_py)
        return (
          <g
            key={`${String(point.tick)}-${String(point.demo_id ?? '')}-${index}`}
            className="map-duel-markers"
            opacity={dim ? 0.2 : 1}
            onClick={() => onPick(point)}
            onPointerEnter={(e) => onHover(point, 'duel', e.currentTarget)}
            onPointerLeave={(e) => onHover(null, 'duel', e.currentTarget)}
          >
            {lines && myOn && oppOn && mx != null && my != null && ox != null && oy != null && (
              <line
                x1={mx}
                y1={my}
                x2={ox}
                y2={oy}
                stroke="var(--text-primary)"
                strokeWidth={marked ? 2 : 1}
                opacity={marked ? 0.9 : 0.4}
                pointerEvents="none"
              />
            )}
            {lines && myOn && oppOn && mx != null && my != null && ox != null && oy != null && (
              <line
                data-map-marker
                x1={mx}
                y1={my}
                x2={ox}
                y2={oy}
                stroke="transparent"
                strokeWidth="14"
                pointerEvents="stroke"
                tabIndex={0}
                onKeyDown={(e) => pickKey(e, point)}
                onFocus={(e) => onHover(point, 'duel', e.currentTarget)}
                onBlur={(e) => onHover(null, 'duel', e.currentTarget)}
              />
            )}
            {myOn && mx != null && my != null && (
              <circle
                data-map-marker
                cx={mx}
                cy={my}
                r="2"
                fill={color}
                stroke={color}
                strokeWidth={marked ? 3 : 2}
                tabIndex={0}
                onKeyDown={(e) => pickKey(e, point)}
                onFocus={(e) => onHover(point, 'player', e.currentTarget)}
                onBlur={(e) => onHover(null, 'player', e.currentTarget)}
              />
            )}
            {oppOn && ox != null && oy != null && (
              <polygon
                data-map-marker
                points={`${ox},${oy - 3.5} ${ox + 3},${oy + 2.5} ${ox - 3},${oy + 2.5}`}
                fill={color}
                stroke={color}
                strokeWidth={marked ? 3 : 2}
                tabIndex={0}
                onKeyDown={(e) => pickKey(e, point)}
                onFocus={(e) => onHover(point, 'opponent', e.currentTarget)}
                onBlur={(e) => onHover(null, 'opponent', e.currentTarget)}
              />
            )}
          </g>
        )
      })}
    </>
  )
}
