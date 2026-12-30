import { type CSSProperties, useEffect, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { Button } from '../../components/Controls'
import { fmtRatio } from '../../lib/fmt'
import { type Translate } from '../../lib/i18n'
import { HeadToHead } from './HeadToHead'
import { byPlace } from './lobby'
import { type MatchBundle, prettyMap } from './model'
import { MovementHeatmap } from './MovementHeatmap'
import { useReplayTarget } from './replayTarget'
import { Segmented } from './TeamTables'

type MapData = MatchBundle['tabs']['map']
type Replay = MatchBundle['tabs']['duels']['replay']
type MarkerRole = 'player' | 'opponent' | 'duel'

const finiteOrNull = (value: unknown) => (typeof value === 'number' && Number.isFinite(value) ? value : null)

type Props = { data: MapData; demoId: string; player: string; replay: Replay; t: Translate }

/** Two questions about the map, said in words: where I fought, and where I spent my time. */
export function MapPoints({ data, demoId, player, replay, t }: Props) {
  const [view, setView] = useState<'duels' | 'movement'>('duels')
  const modes = [
    ['duels', t('map_mode_fights', 'Fights'), t('map_mode_fights_help', 'Where you killed and where you died')],
    ['movement', t('map_mode_time', 'Time spent'), t('map_mode_time_help', 'Where you stood while alive')],
  ] as const
  return (
    <>
      <div className="map-modes" role="group" aria-label={t('tab_map', 'Map')}>
        {modes.map(([id, label, help]) => (
          <Button key={id} variant="unstyled" className="map-mode" aria-pressed={view === id} onClick={() => setView(id)}>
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
          {data.map ? prettyMap(data.map) : ''}: <b className="up">{kills}</b> {t('col_kills', 'kills')} · <b className="down">{deaths}</b>{' '}
          {t('col_deaths', 'deaths')}
        </span>
      </div>
      <p className="map-howto">
        {mode === 'places' && !activeZone
          ? t(
              'map_howto_places',
              'A circle is a place you fought in: its name and kills–deaths. Green — you won more there, red — lost more. Bigger means more duels. Click one to see them.',
            )
          : t(
              'map_howto_points',
              'Dot — you, triangle — the opponent, the line joins the two. Blue — you got the kill, red — you died. Click a duel for details.',
            )}
      </p>
      <div className="map-analysis-layout">
        <div>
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
                zones.map((z) => {
                  const radius = Math.min(60, 22 + z.n * 4)
                  const tone = z.kills === z.deaths ? 'even' : z.kills > z.deaths ? 'won' : 'lost'
                  const state = z.name === place ? ' selected' : z.name === over ? ' over' : activeZone ? ' dim' : ''
                  return (
                    <g
                      key={z.name}
                      className={`map-zone-marker ${tone}${state}`}
                      data-map-marker
                      role="button"
                      tabIndex={0}
                      aria-label={`${z.name}: ${z.kills}–${z.deaths}`}
                      onClick={() => setPlace(z.name === place ? null : z.name)}
                      onPointerEnter={() => setOver(z.name)}
                      onPointerLeave={() => setOver(null)}
                      onKeyDown={(e) => {
                        if (e.key === 'Enter' || e.key === ' ') {
                          e.preventDefault()
                          setPlace(z.name)
                        }
                      }}
                    >
                      <circle cx={z.x} cy={z.y} r={radius} />
                      {!activeZone && (
                        <>
                          <text x={z.x} y={z.y} textAnchor="middle" dominantBaseline="central">
                            {z.kills}–{z.deaths}
                          </text>
                          <text className="map-zone-name" x={z.x} y={z.y - radius - 8} textAnchor="middle">
                            {z.name}
                          </text>
                        </>
                      )}
                    </g>
                  )
                })}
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
                      x: Math.max(0, Math.min(bounds.width - 220, marker.right - bounds.left + 8)),
                      y: Math.max(0, Math.min(bounds.height - 120, marker.top - bounds.top)),
                    })
                  }}
                />
              )}
            </svg>
            {hover && (
              <div className="map-point-tooltip" role="tooltip" style={{ left: hover.x, top: hover.y }}>
                <strong>
                  {t(hover.point.result === 'kill' ? 'map_you_killed' : 'map_you_died', hover.point.result === 'kill' ? 'You killed' : 'You died to')}{' '}
                  {String(hover.point.opponent_name || t('col_opponent', 'Opponent'))}
                </strong>
                {weaponLabel(hover.point, t) && (
                  <span className="map-point-weapon">
                    <WeaponIcon icon={weaponIcon(hover.point, data)} />
                    {weaponLabel(hover.point, t)}
                    {hover.point.headshot ? ' · HS' : ''}
                  </span>
                )}
                <span>
                  {t('col_round', 'Round')} {String(hover.point.round)} · {String(hover.point.my_side || '—')} · {String(hover.point.zone || '—')} ·{' '}
                  {fmtRatio(finiteOrNull(hover.point.distance), 0)} u
                </span>
              </div>
            )}
          </div>
          <div className="map-zoom-controls">
            <Button
              scale="sm"
              aria-label={t('map_zoom_in', 'Zoom in')}
              onClick={() => {
                setZoom((z) => Math.min(4, z * 1.25))
                setPan({ x: 0, y: 0 })
              }}
            >
              +
            </Button>
            <Button
              scale="sm"
              aria-label={t('map_zoom_out', 'Zoom out')}
              onClick={() => {
                setZoom((z) => Math.max(1, z / 1.25))
                setPan({ x: 0, y: 0 })
              }}
            >
              −
            </Button>
            <Button scale="sm" onClick={reset}>
              {t('map_reset_view', 'Reset view')}
            </Button>
          </div>
        </div>
        <aside className="map-analysis-sidebar">
          {picked && <PickedPanel point={picked} data={data} t={t} onClear={() => setPicked(null)} onWatch={() => watch(picked)} />}
          {activeZone ? (
            <section className="panel map-place-panel">
              <div className="panel-head">
                <h3>
                  {activeZone.name}: {activeZone.kills}–{activeZone.deaths}
                </h3>
                <Button scale="sm" onClick={() => setPlace(null)}>
                  ← {t('map_all_zones', 'All places')}
                </Button>
              </div>
              <ul className="place-duels">
                {inPlace.map((point, index) => (
                  <li key={`${String(point.tick)}-${index}`} className={point.result === 'kill' ? 'won' : 'lost'}>
                    <button type="button" aria-pressed={picked === point} onClick={() => setPicked(point)}>
                      <span>R{String(point.round)}</span>
                      <b>{String(point.opponent_name ?? '—')}</b>
                      <span>
                        {weaponLabel(point, t)}
                        {point.headshot ? ' · HS' : ''}
                      </span>
                    </button>
                    <Button scale="sm" onClick={() => watch(point)} aria-label={`${t('map_watch', 'Watch in replay')}: R${String(point.round)}`}>
                      ▶
                    </Button>
                  </li>
                ))}
              </ul>
            </section>
          ) : (
            <HeadToHead
              title={t('map_by_place', 'Where you fought')}
              items={byPlace(scoped)}
              onSelect={setPlace}
              onHover={setOver}
              selected={place}
              t={t}
            />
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

type MapPoint = MapData['points'][number]

function weaponKey(point: MapPoint): string {
  return typeof point.weapon_key === 'string' ? point.weapon_key : ''
}

function weaponLabel(point: MapPoint, t: Translate): string {
  const key = weaponKey(point)
  const raw = typeof point.weapon === 'string' ? point.weapon : ''
  if (key) return t(`weapon_${key}`, raw.replace(/_/g, ' ') || key)
  return raw ? raw.replace(/_/g, ' ') : ''
}

function weaponIcon(point: MapPoint, data: MapData): [string, number, number] | undefined {
  const key = weaponKey(point)
  return key ? data.weapon_icons?.[key] : undefined
}

function WeaponIcon({ icon }: { icon?: [string, number, number] }) {
  if (!icon) return null
  return (
    <span
      aria-hidden="true"
      className="weapon-icon"
      style={{ '--weapon-icon': `url("${icon[0]}")`, '--weapon-ar': icon[1] / Math.max(icon[2], 1) } as CSSProperties}
    />
  )
}

function PickedPanel({
  point,
  data,
  t,
  onClear,
  onWatch,
}: {
  point: MapPoint
  data: MapData
  t: Translate
  onClear: () => void
  onWatch: () => void
}) {
  const you = data.player_name || t('col_player', 'Player')
  const opponent = String(point.opponent_name || t('col_opponent', 'Opponent'))
  const won = point.result === 'kill'
  const rows: Array<[string, string]> = [
    [t('col_round', 'Round'), String(point.round ?? '—')],
    [t('col_side', 'Side'), String(point.my_side || '—')],
    [t('col_zone', 'Zone'), String(point.zone || '—')],
    [t('col_distance', 'Distance'), point.distance != null ? `${fmtRatio(finiteOrNull(point.distance), 0)} u` : '—'],
  ]
  return (
    <section className="panel map-detail-panel map-picked-panel">
      <div className="map-picked-head">
        <h3>{t('map_selected_event', 'Selected duel')}</h3>
        <Button scale="sm" onClick={onClear}>
          {t('map_clear_selection', 'Clear')}
        </Button>
      </div>
      <div className="map-picked-duel">
        <strong className={won ? 'up' : 'down'}>{won ? you : opponent}</strong>
        <span className="map-picked-weapon">
          <WeaponIcon icon={weaponIcon(point, data)} />
          {weaponLabel(point, t)}
          {point.headshot ? ' · HS' : ''}
        </span>
        <strong>{won ? opponent : you}</strong>
      </div>
      <dl className="map-detail-stats">
        {rows.map(([label, value]) => (
          <div key={label}>
            <dt>{label}</dt>
            <dd>{value}</dd>
          </div>
        ))}
      </dl>
      <Button onClick={onWatch}>▶ {t('map_watch', 'Watch in replay')}</Button>
    </section>
  )
}
