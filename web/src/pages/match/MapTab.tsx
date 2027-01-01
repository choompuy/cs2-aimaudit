import { useEffect, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { Button } from '../../components/Controls'
import { Icon } from '../../components/Icon'
import { type Translate } from '../../lib/i18n'
import { byPlace } from './lobby'
import { finiteOrNull, KillFeed, MapLegend, MapZoom, PickedPanel, PlaceDuels, PlaceList, ZoneMarker, type MapData, type MapPoint } from './mapParts'
import { type MatchBundle, prettyMap } from './model'
import { MovementHeatmap } from './MovementHeatmap'
import { useReplayTarget } from './replayTarget'
import { Segmented } from './TeamTables'

type Replay = MatchBundle['tabs']['duels']['replay']
type MarkerRole = 'player' | 'opponent' | 'duel'
type Props = { data: MapData; demoId: string; player: string; replay: Replay; t: Translate }

/** Two questions about the map: where I fought, and where I spent my time. */
export function MapPoints({ data, demoId, player, replay, t }: Props) {
  const [view, setView] = useState<'duels' | 'movement'>('duels')
  const modes = [
    ['duels', 'crosshair', t('map_mode_fights', 'Fights'), t('map_mode_fights_help', 'Where you killed and where you died')],
    ['movement', 'clock', t('map_mode_time', 'Time spent'), t('map_mode_time_help', 'Where you stood while alive')],
  ] as const
  return (
    <>
      <div className="map-modes" role="group" aria-label={t('tab_map', 'Map')}>
        {modes.map(([id, icon, label, help]) => (
          <Button key={id} variant="unstyled" className="map-mode" aria-pressed={view === id} onClick={() => setView(id)}>
            <Icon name={icon} size={18} />
            <b>{label}</b>
            <span>{help}</span>
          </Button>
        ))}
      </div>
      {view === 'movement' ? (
        <MovementHeatmap demoId={demoId} player={player} map={data.map} t={t} />
      ) : (
        <DuelMapPoints data={data} demoId={demoId} replay={replay} t={t} />
      )}
    </>
  )
}

function DuelMapPoints({ data, demoId, replay, t }: { data: MapData; demoId: string; replay: Replay; t: Translate }) {
  const [show, setShow] = useState<'both' | 'kills' | 'deaths'>('both')
  const [mode, setMode] = useState<'places' | 'points'>('places')
  const [level, setLevel] = useState<'upper' | 'lower'>('upper')
  const [side, setSide] = useState<'all' | 'CT' | 'T'>('all')
  const [place, setPlace] = useState<string | null>(null)
  const [over, setOver] = useState<string | null>(null)
  const [picked, setPicked] = useState<MapPoint | null>(null)
  const [zoom, setZoom] = useState(1)
  const [pan, setPan] = useState({ x: 0, y: 0 })
  const frame = useRef<HTMLDivElement>(null)
  const [hover, setHover] = useState<{ point: MapPoint; role: MarkerRole; x: number; y: number } | null>(null)
  const drag = useRef<{ x: number; y: number; px: number; py: number } | null>(null)
  const navigate = useNavigate()
  const openReplay = useReplayTarget((state) => state.open)
  useEffect(() => setPicked(null), [side, show, level, place])
  useEffect(() => {
    const el = frame.current
    if (!el) return
    const wheel = (event: WheelEvent) => {
      event.preventDefault()
      setZoom((z) => Math.max(1, Math.min(4, z * (event.deltaY < 0 ? 1.2 : 1 / 1.2))))
      setPan({ x: 0, y: 0 })
    }
    el.addEventListener('wheel', wheel, { passive: false })
    return () => el.removeEventListener('wheel', wheel)
  }, [data.has_positions])
  if (!data.has_positions)
    return <div className="state-panel">{t('map_no_positions', 'No kill/death position data is available for this match.')}</div>
  const scoped = data.points.filter(
    (point) =>
      (side === 'all' || point.my_side === side) &&
      (!data.has_lower || Boolean(point.my_lower) === (level === 'lower')) &&
      (show === 'both' || point.result === (show === 'kills' ? 'kill' : 'death')),
  )
  const zones = zoneStats(scoped)
  const activeZone = zones.find((z) => z.name === place)
  const inPlace = activeZone ? scoped.filter((point) => point.zone === place) : []
  const marked = activeZone ? inPlace : mode === 'points' || !zones.length ? scoped : []
  const zoomBy = (factor: number) => {
    setZoom((z) => Math.max(1, Math.min(4, z * factor)))
    setPan({ x: 0, y: 0 })
  }
  const kills = scoped.filter((point) => point.result === 'kill').length
  const deaths = scoped.filter((point) => point.result === 'death').length
  const size = data.radar_size / zoom
  const limit = (v: number) => Math.max(-(data.radar_size - size) / 2, Math.min((data.radar_size - size) / 2, v))
  const watch = (point: MapPoint) => {
    const go = replay[String(point.tick)]
    if (go) {
      openReplay(go)
      navigate(`/match/${encodeURIComponent(demoId)}/replay`)
    }
  }
  const reset = () => {
    setZoom(1)
    setPan({ x: 0, y: 0 })
    setPlace(null)
  }
  return (
    <section className="map-view-section">
      <div className="map-controls">
        <Segmented
          value={mode}
          onChange={(value) => {
            setMode(value)
            setPlace(null)
          }}
          options={[
            ['places', t('map_by_places', 'By place')],
            ['points', t('map_by_points', 'Every duel')],
          ]}
        />
        <Segmented
          value={show}
          onChange={setShow}
          options={[
            ['both', t('res_both', 'Both')],
            ['kills', t('col_kills', 'Kills')],
            ['deaths', t('col_deaths', 'Deaths')],
          ]}
        />
        <Segmented
          value={side}
          onChange={(value) => {
            setSide(value)
            setPlace(null)
          }}
          options={[
            ['all', t('map_all_sides', 'All sides')],
            ['CT', 'CT'],
            ['T', 'T'],
          ]}
        />
        {data.has_lower && (
          <Segmented
            value={level}
            onChange={setLevel}
            options={[
              ['upper', t('map_upper', 'Upper')],
              ['lower', t('map_lower', 'Lower')],
            ]}
          />
        )}
        <span className="map-totals">
          <b>{data.map ? prettyMap(data.map) : ''}</b>
          <span className="up" title={t('col_kills', 'Kills')}>
            <Icon name="crosshair" size={14} />
            {kills}
          </span>
          <span className="down" title={t('col_deaths', 'Deaths')}>
            <Icon name="skull" size={14} />
            {deaths}
          </span>
        </span>
      </div>
      <div className="map-analysis-layout">
        <div className="radar-frame map-analysis-frame" ref={frame}>
          <svg
            viewBox={`${(data.radar_size - size) / 2 + limit(pan.x)} ${(data.radar_size - size) / 2 + limit(pan.y)} ${size} ${size}`}
            role="img"
            onClick={(e) => {
              if ((e.target as Element).closest('[data-map-marker]')) return
              setPlace(null)
              setPicked(null)
              setHover(null)
            }}
            aria-label={`${data.map ?? t('tab_map', 'Map')} ${t('map_kill_death_positions', 'kill and death positions')}`}
            onPointerDown={(e) => {
              if (zoom <= 1 || (e.target as Element).closest('[data-map-marker]')) return
              drag.current = { x: e.clientX, y: e.clientY, px: pan.x, py: pan.y }
              e.currentTarget.setPointerCapture(e.pointerId)
            }}
            onPointerMove={(e) => {
              if (!drag.current) return
              const scale = size / e.currentTarget.getBoundingClientRect().width
              setPan({
                x: limit(drag.current.px - (e.clientX - drag.current.x) * scale),
                y: limit(drag.current.py - (e.clientY - drag.current.y) * scale),
              })
            }}
            onPointerUp={() => {
              drag.current = null
            }}
            onPointerCancel={() => {
              drag.current = null
            }}
          >
            <RadarBackground data={data} />
            {mode === 'places' &&
              zones.map((zone) => (
                <ZoneMarker
                  key={zone.name}
                  zone={zone}
                  state={zone.name === place ? 'selected' : zone.name === over ? 'over' : activeZone ? 'dim' : ''}
                  onPick={() => setPlace(zone.name === place ? null : zone.name)}
                  onOver={setOver}
                />
              ))}
            {marked.length > 0 && (
              <PointMarkers
                points={marked}
                data={data}
                level={level}
                lines
                active={hover?.point ?? null}
                picked={picked}
                onPick={setPicked}
                onHover={(point, role, element) => {
                  const bounds = frame.current?.getBoundingClientRect()
                  if (!point || !bounds) {
                    setHover(null)
                    return
                  }
                  const marker = element.getBoundingClientRect()
                  setHover({
                    point,
                    role,
                    x: Math.max(0, Math.min(bounds.width - 260, marker.right - bounds.left + 8)),
                    y: Math.max(0, Math.min(bounds.height - 90, marker.top - bounds.top)),
                  })
                }}
              />
            )}
          </svg>
          <MapZoom onIn={() => zoomBy(1.25)} onOut={() => zoomBy(0.8)} onReset={reset} t={t} />
          <MapLegend
            points={mode === 'points' || Boolean(activeZone)}
            help={
              mode === 'places' && !activeZone
                ? t(
                    'map_howto_places',
                    'A circle is a place you fought in: its name and kills–deaths. The ring is split between your kills (green) and deaths (red). Click a circle to see the duels.',
                  )
                : t('map_howto_points', 'The dot is you, the triangle the opponent, the line joins the two. Click a duel for details.')
            }
            t={t}
          />
          {hover && (
            <div className="map-point-tooltip" role="tooltip" style={{ left: hover.x, top: hover.y }}>
              <KillFeed point={hover.point} data={data} t={t} />
              <span>
                {t('col_round', 'Round')} {String(hover.point.round)} · {String(hover.point.my_side || '—')} · {String(hover.point.zone || '—')}
              </span>
            </div>
          )}
        </div>
        <aside className="map-analysis-sidebar">
          {picked && <PickedPanel point={picked} data={data} t={t} onClear={() => setPicked(null)} onWatch={() => watch(picked)} />}
          {activeZone ? (
            <PlaceDuels
              place={activeZone}
              points={inPlace}
              picked={picked}
              data={data}
              onPick={setPicked}
              onWatch={watch}
              onBack={() => setPlace(null)}
              t={t}
            />
          ) : (
            <PlaceList places={byPlace(scoped)} onPick={setPlace} onOver={setOver} t={t} />
          )}
        </aside>
      </div>
      {!data.radar_uri && (
        <div className="filter-note">
          {t('map_no_radar', 'No calibrated radar image is installed for this map. Positions are shown on a normalized coordinate grid.').replace(
            '{map}',
            data.map ?? '',
          )}
        </div>
      )}
    </section>
  )
}

function zoneStats(points: MapData['points']) {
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
function RadarBackground({ data }: { data: MapData }) {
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

function PointMarkers({
  points,
  data,
  level,
  lines,
  active,
  picked,
  onHover,
  onPick,
}: {
  points: MapData['points']
  data: MapData
  level: 'upper' | 'lower'
  lines: boolean
  active: MapData['points'][number] | null
  picked: MapData['points'][number] | null
  onHover: (point: MapData['points'][number] | null, role: MarkerRole, element: SVGElement) => void
  onPick: (point: MapData['points'][number]) => void
}) {
  const pickKey = (e: { key: string; preventDefault: () => void }, point: MapData['points'][number]) => {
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
        const color = point.result === 'kill' ? 'var(--secondary)' : 'var(--negative)'
        const marked = active === point || picked === point
        const dim = (active || picked) && !marked
        const mx = finiteOrNull(point.my_px),
          my = finiteOrNull(point.my_py),
          ox = finiteOrNull(point.opp_px),
          oy = finiteOrNull(point.opp_py)
        return (
          <g key={`${String(point.tick)}-${index}`} className="map-duel-markers" opacity={dim ? 0.2 : 1}>
            {lines && myOn && oppOn && mx != null && my != null && ox != null && oy != null && (
              <line x1={mx} y1={my} x2={ox} y2={oy} stroke={color} strokeWidth={marked ? 3 : 2} opacity={marked ? 1 : 0.65} pointerEvents="none" />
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
                onClick={() => onPick(point)}
                onKeyDown={(e) => pickKey(e, point)}
                onPointerEnter={(e) => onHover(point, 'duel', e.currentTarget)}
                onPointerLeave={(e) => onHover(null, 'duel', e.currentTarget)}
                onFocus={(e) => onHover(point, 'duel', e.currentTarget)}
                onBlur={(e) => onHover(null, 'duel', e.currentTarget)}
              />
            )}
            {myOn && mx != null && my != null && (
              <circle
                data-map-marker
                cx={mx}
                cy={my}
                r="7"
                fill={color}
                stroke="var(--surface-1)"
                strokeWidth={marked ? 3 : 2}
                tabIndex={0}
                onClick={() => onPick(point)}
                onKeyDown={(e) => pickKey(e, point)}
                onPointerEnter={(e) => onHover(point, 'player', e.currentTarget)}
                onPointerLeave={(e) => onHover(null, 'player', e.currentTarget)}
                onFocus={(e) => onHover(point, 'player', e.currentTarget)}
                onBlur={(e) => onHover(null, 'player', e.currentTarget)}
              />
            )}
            {oppOn && ox != null && oy != null && (
              <polygon
                data-map-marker
                points={`${ox},${oy - 10} ${ox + 9},${oy + 7} ${ox - 9},${oy + 7}`}
                fill="var(--surface-1)"
                stroke={color}
                strokeWidth={marked ? 4 : 3}
                tabIndex={0}
                onClick={() => onPick(point)}
                onKeyDown={(e) => pickKey(e, point)}
                onPointerEnter={(e) => onHover(point, 'opponent', e.currentTarget)}
                onPointerLeave={(e) => onHover(null, 'opponent', e.currentTarget)}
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
