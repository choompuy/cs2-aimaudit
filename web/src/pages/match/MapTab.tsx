import { Input } from '../../components/Controls'
import { type CSSProperties, useEffect, useRef, useState } from 'react'
import { Button } from '../../components/Controls'
import { fmtRatio } from '../../lib/fmt'
import { type Translate } from '../../lib/i18n'
import { type MatchBundle, prettyMap } from './model'
import { HeadToHead } from './HeadToHead'
import { byPlace } from './lobby'
import { Segmented } from './TeamTables'
import { MovementHeatmap } from './MovementHeatmap'

function Toggle({ label, checked, onChange }: { label: string; checked: boolean; onChange: (value: boolean) => void }) {
  return (
    <label className="map-toggle">
      <Input type="checkbox" checked={checked} onChange={(event) => onChange(event.target.checked)} /> {label}
    </label>
  )
}

type MapData = MatchBundle['tabs']['map']
type MarkerRole = 'player' | 'opponent' | 'duel'

const finiteOrNull = (value: unknown) => (typeof value === 'number' && Number.isFinite(value) ? value : null)

export function MapPoints({ data, demoId, player, t }: { data: MapData; demoId: string; player: string; t: Translate }) {
  const [view, setView] = useState<'duels' | 'movement'>('duels')
  return (
    <>
      <div className="map-view-switch">
        <Segmented
          value={view}
          onChange={setView}
          options={[
            ['duels', t('dash_duels', 'Duels')],
            ['movement', t('map_time_heatmap', 'Time heatmap')],
          ]}
        />
      </div>
      {view === 'movement' ? <MovementHeatmap demoId={demoId} player={player} map={data.map} t={t} /> : <DuelMapPoints data={data} t={t} />}
    </>
  )
}

function DuelMapPoints({ data, t }: { data: MapData; t: Translate }) {
  const [show, setShow] = useState<'both' | 'kills' | 'deaths'>('both')
  const [lines, setLines] = useState(true)
  const [level, setLevel] = useState<'upper' | 'lower'>('upper')
  const [side, setSide] = useState<'all' | 'CT' | 'T'>('all')
  const [zone, setZone] = useState<string | null>(null)
  const [picked, setPicked] = useState<MapData['points'][number] | null>(null)
  const [zoom, setZoom] = useState(1)
  const [pan, setPan] = useState({ x: 0, y: 0 })
  const frame = useRef<HTMLDivElement>(null)
  const [hover, setHover] = useState<{ point: MapData['points'][number]; role: MarkerRole; x: number; y: number } | null>(null)
  const drag = useRef<{ x: number; y: number; px: number; py: number } | null>(null)
  useEffect(() => setPicked(null), [side, show, level, zone])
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
  const activeZone = zones.find((z) => z.name === zone)
  const points = activeZone ? scoped.filter((point) => point.zone === zone) : scoped
  const kills = scoped.filter((point) => point.result === 'kill').length
  const deaths = scoped.filter((point) => point.result === 'death').length
  const size = data.radar_size / zoom
  const limit = (v: number) => Math.max(-(data.radar_size - size) / 2, Math.min((data.radar_size - size) / 2, v))
  return (
    <section className="map-view-section">
      <div className="section-heading">
        <h2>{data.map ? prettyMap(data.map) : t('tab_map', 'Map')}</h2>
        <span>
          {scoped.length} {t('dash_duels', 'duels')} · {kills} {t('col_kills', 'kills')} · {deaths} {t('col_deaths', 'deaths')}
        </span>
      </div>
      <div className="map-controls">
        <Segmented
          value={side}
          onChange={(v) => {
            setSide(v)
            setZone(null)
          }}
          options={[
            ['all', t('map_all_sides', 'All sides')],
            ['CT', 'CT'],
            ['T', 'T'],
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
        <Toggle label={t('map_link_killer_victim', 'Link killer and victim')} checked={lines} onChange={setLines} />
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
      </div>
      <div className="map-analysis-layout">
        <div>
          <div className="radar-frame map-analysis-frame" ref={frame}>
            <svg
              viewBox={`${(data.radar_size - size) / 2 + limit(pan.x)} ${(data.radar_size - size) / 2 + limit(pan.y)} ${size} ${size}`}
              role="img"
              onClick={(e) => {
                if ((e.target as Element).closest('[data-map-marker]')) return
                if (activeZone) setZone(null)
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
              {!activeZone &&
                zones.map((z) => (
                  <g
                    key={z.name}
                    className="map-zone-marker"
                    data-map-marker
                    role="button"
                    tabIndex={0}
                    aria-label={z.name}
                    onClick={() => setZone(z.name)}
                    onKeyDown={(e) => {
                      if (e.key === 'Enter' || e.key === ' ') {
                        e.preventDefault()
                        setZone(z.name)
                      }
                    }}
                  >
                    <circle
                      cx={z.x}
                      cy={z.y}
                      r={Math.min(65, 26 + z.n * 5)}
                      fill={z.kills === z.deaths ? 'var(--warning)' : z.kills > z.deaths ? 'var(--positive)' : 'var(--negative)'}
                      fillOpacity=".55"
                      stroke="var(--surface-1)"
                      strokeWidth="2"
                    />
                    <text x={z.x} y={z.y - 7} textAnchor="middle" dominantBaseline="central">
                      {Math.round(z.share)}%
                    </text>
                    <text className="map-zone-kd" x={z.x} y={z.y + 13} textAnchor="middle">
                      K/D {zoneRatio(z.kills, z.deaths)}
                    </text>
                    <title>
                      {z.name} · {z.kills} / {z.deaths}
                    </title>
                  </g>
                ))}
              {(activeZone || !zones.length) && (
                <PointMarkers
                  points={points}
                  data={data}
                  level={level}
                  lines={lines}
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
                  {hover.role === 'player'
                    ? data.player_name || t('col_player', 'Player')
                    : hover.role === 'opponent'
                      ? String(hover.point.opponent_name || t('col_opponent', 'Opponent'))
                      : `${data.player_name || t('col_player', 'Player')} · ${String(hover.point.opponent_name || t('col_opponent', 'Opponent'))}`}
                </strong>
                <span>
                  {t('col_round', 'Round')} {String(hover.point.round)} ·{' '}
                  {t(hover.point.result === 'kill' ? 'res_kill' : 'res_death', String(hover.point.result))}
                </span>
                {weaponLabel(hover.point, t) && (
                  <span className="map-point-weapon">
                    <WeaponIcon icon={weaponIcon(hover.point, data)} />
                    {weaponLabel(hover.point, t)}
                    {hover.point.headshot ? ' · HS' : ''}
                  </span>
                )}
                <span>
                  {String(hover.point.my_side || '—')} · {String(hover.point.zone || '—')}
                </span>
                <span>
                  {t('col_distance', 'Distance')}: {fmtRatio(finiteOrNull(hover.point.distance), 0)} u{hover.point.headshot ? ' · HS' : ''}
                </span>
              </div>
            )}
          </div>
          <div className="map-zoom-controls">
            <Button
              scale="sm"
              onClick={() => {
                setZoom((z) => Math.min(4, z * 1.25))
                setPan({ x: 0, y: 0 })
              }}
            >
              +
            </Button>
            <Button
              scale="sm"
              onClick={() => {
                setZoom((z) => Math.max(1, z / 1.25))
                setPan({ x: 0, y: 0 })
              }}
            >
              −
            </Button>
            <Button
              scale="sm"
              onClick={() => {
                setZoom(1)
                setPan({ x: 0, y: 0 })
                setZone(null)
              }}
            >
              {t('map_reset_view', 'Reset view')}
            </Button>
          </div>
        </div>
        <aside className="map-analysis-sidebar">
          <div className="map-summary-grid">
            {[
              [t('col_kills', 'Kills'), kills],
              [t('col_deaths', 'Deaths'), deaths],
              ['K/D', zoneRatio(kills, deaths)],
            ].map(([label, value]) => (
              <div className="map-summary-stat" key={label}>
                <span>{label}</span>
                <strong>{value}</strong>
              </div>
            ))}
          </div>
          {picked && <PickedPanel point={picked} data={data} t={t} onClear={() => setPicked(null)} />}
          <section className="panel map-detail-panel">
            <h3>{activeZone?.name || t('map_all_zones', 'All zones')}</h3>
            {activeZone && (
              <Button scale="sm" onClick={() => setZone(null)}>
                {t('map_all_zones', 'All zones')}
              </Button>
            )}
            <div className="map-side-stats">
              {(['CT', 'T'] as const).map((team) => {
                const events = points.filter((point) => point.my_side === team)
                const k = events.filter((point) => point.result === 'kill').length
                const d = events.filter((point) => point.result === 'death').length
                return (
                  <div key={team}>
                    <strong>{team}</strong>
                    <span>
                      {t('col_kills', 'Kills')}: {k} · {t('col_deaths', 'Deaths')}: {d}
                    </span>
                  </div>
                )
              })}
            </div>
          </section>
          <HeadToHead title={t('map_by_place', 'Where you fought')} items={byPlace(points).slice(0, 10)} t={t} />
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
      <MapLegend t={t} playerName={data.player_name} />
    </section>
  )
}

function zoneRatio(kills: number, deaths: number) {
  return deaths ? (kills / deaths).toFixed(1) : String(kills)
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

function PickedPanel({ point, data, t, onClear }: { point: MapPoint; data: MapData; t: Translate; onClear: () => void }) {
  const player = data.player_name || t('col_player', 'Player')
  const opponent = String(point.opponent_name || t('col_opponent', 'Opponent'))
  const killer = point.result === 'kill' ? player : opponent
  const victim = point.result === 'kill' ? opponent : player
  const wLabel = weaponLabel(point, t)
  const rows: Array<[string, string]> = [
    [t('col_round', 'Round'), String(point.round ?? '—')],
    [t('col_result', 'Result'), t(point.result === 'kill' ? 'res_kill' : 'res_death', String(point.result))],
    [t('col_weapon', 'Weapon'), wLabel || '—'],
    [t('col_distance', 'Distance'), point.distance != null ? `${fmtRatio(finiteOrNull(point.distance), 0)} u` : '—'],
    [t('col_zone', 'Zone'), String(point.zone || '—')],
    [t('col_side', 'Side'), String(point.my_side || '—')],
  ]
  return (
    <section className="panel map-detail-panel map-picked-panel">
      <div className="map-picked-head">
        <h3>{t('map_selected_event', 'Selected event')}</h3>
        <Button scale="sm" onClick={onClear}>
          {t('map_clear_selection', 'Clear')}
        </Button>
      </div>
      <div className="map-picked-duel">
        <strong style={{ color: 'var(--secondary)' }}>{killer}</strong>
        <span className="map-picked-weapon">
          <WeaponIcon icon={weaponIcon(point, data)} />
          {wLabel}
          {point.headshot ? ' · HS' : ''}
        </span>
        <strong style={{ color: 'var(--negative)' }}>{victim}</strong>
      </div>
      <dl className="map-detail-stats">
        {rows.map(([label, value]) => (
          <div key={label}>
            <dt>{label}</dt>
            <dd>{value}</dd>
          </div>
        ))}
      </dl>
    </section>
  )
}

function MapLegend({ t, playerName }: { t: Translate; playerName?: string }) {
  return (
    <div className="map-legend">
      <span>
        <i className="legend-circle" /> {playerName || t('col_player', 'Player')}
      </span>
      <span>
        <i className="legend-triangle" /> {t('col_opponent', 'Opponent')}
      </span>
      <span>
        <i className="legend-kill" /> {t('res_kill', 'Kill')}
      </span>
      <span>
        <i className="legend-death" /> {t('res_death', 'Death')}
      </span>
    </div>
  )
}
