import { type CSSProperties } from 'react'
import { Button } from '../../components/Controls'
import { Help } from '../../components/Help'
import { Icon, type IconName } from '../../components/Icon'
import { fmtRatio } from '../../lib/fmt'
import { type Translate } from '../../lib/i18n'
import { type Matchup } from './lobby'
import { type MatchBundle } from './model'

export type MapData = MatchBundle['tabs']['map']
export type MapPoint = MapData['points'][number]

export const finiteOrNull = (value: unknown) => (typeof value === 'number' && Number.isFinite(value) ? value : null)

const weaponKey = (point: MapPoint) => (typeof point.weapon_key === 'string' ? point.weapon_key : '')

function weaponLabel(point: MapPoint, t: Translate): string {
  const key = weaponKey(point)
  const raw = typeof point.weapon === 'string' ? point.weapon : ''
  if (key) return t(`weapon_${key}`, raw.replace(/_/g, ' ') || key)
  return raw ? raw.replace(/_/g, ' ') : ''
}

/** A weapon or status silhouette (Juknum/counter-strike-icons), tinted by the text colour. */
function GameIcon({ icon }: { icon?: [string, number, number] }) {
  if (!icon) return null
  return (
    <span
      aria-hidden="true"
      className="weapon-icon"
      style={{ '--weapon-icon': `url("${icon[0]}")`, '--weapon-ar': icon[1] / Math.max(icon[2], 1) } as CSSProperties}
    />
  )
}

/** One duel as the game's kill feed writes it: killer, weapon, headshot, victim. */
export function KillFeed({ point, data, t }: { point: MapPoint; data: MapData; t: Translate }) {
  const you = data.player_name || t('col_player', 'Player')
  const opponent = String(point.opponent_name || t('col_opponent', 'Opponent'))
  const won = point.result === 'kill'
  const label = weaponLabel(point, t)
  const gun = data.weapon_icons?.[weaponKey(point)]
  const headshot = data.weapon_icons?.headshot
  return (
    <span className={`kill-feed ${won ? 'won' : 'lost'}`}>
      <b className={won ? 'you' : undefined}>{won ? you : opponent}</b>
      <span className="kill-weapon" title={label} aria-label={label}>
        {gun ? <GameIcon icon={gun} /> : <em>{label}</em>}
        {Boolean(point.headshot) && (
          <span className="kill-headshot" title={t('m_hs_short', 'Headshot')} aria-label={t('m_hs_short', 'Headshot')}>
            {headshot ? <GameIcon icon={headshot} /> : <em>HS</em>}
          </span>
        )}
      </span>
      <b className={won ? undefined : 'you'}>{won ? opponent : you}</b>
    </span>
  )
}

const ZONE_WIDTH = 9 // of one letter of the name pill, in radar units

/** A place: a ring split into the kills (green) and deaths (red) there, the score inside. */
export function ZoneMarker({
  zone,
  state,
  onPick,
  onOver,
}: {
  zone: { name: string; x: number; y: number; n: number; kills: number; deaths: number }
  state: '' | 'selected' | 'over' | 'dim'
  onPick: () => void
  onOver: (name: string | null) => void
}) {
  const radius = Math.min(46, 24 + zone.n * 2.5)
  const share = (zone.kills / Math.max(1, zone.kills + zone.deaths)) * 100
  const width = zone.name.length * ZONE_WIDTH + 18
  return (
    <g
      className={`map-zone-marker ${state}`}
      data-map-marker
      role="button"
      tabIndex={0}
      aria-label={`${zone.name}: ${zone.kills}–${zone.deaths}`}
      onClick={onPick}
      onPointerEnter={() => onOver(zone.name)}
      onPointerLeave={() => onOver(null)}
      onKeyDown={(event) => {
        if (event.key !== 'Enter' && event.key !== ' ') return
        event.preventDefault()
        onPick()
      }}
    >
      <circle className="zone-base" cx={zone.x} cy={zone.y} r={radius} />
      <circle
        className="zone-share"
        cx={zone.x}
        cy={zone.y}
        r={radius}
        pathLength="100"
        strokeDasharray={`${share} 100`}
        transform={`rotate(-90 ${zone.x} ${zone.y})`}
      />
      {state !== 'selected' && (
        <>
          <text className="zone-score" x={zone.x} y={zone.y} textAnchor="middle" dominantBaseline="central">
            {zone.kills}–{zone.deaths}
          </text>
          <rect className="zone-pill" x={zone.x - width / 2} y={zone.y + radius + 5} width={width} height="24" rx="6" />
          <text className="zone-name" x={zone.x} y={zone.y + radius + 17} textAnchor="middle" dominantBaseline="central">
            {zone.name}
          </text>
        </>
      )}
    </g>
  )
}

/** What the marks mean, inside the map; the long explanation waits behind "?". */
export function MapLegend({ points, help, t }: { points: boolean; help: string; t: Translate }) {
  return (
    <div className="map-overlay map-key">
      {points && (
        <>
          <span>
            <svg viewBox="0 0 10 10" aria-hidden="true">
              <circle cx="5" cy="5" r="4" />
            </svg>
            {t('map_you', 'You')}
          </span>
          <span>
            <svg viewBox="0 0 10 10" aria-hidden="true">
              <polygon points="5,1 9,9 1,9" />
            </svg>
            {t('col_opponent', 'Opponent')}
          </span>
        </>
      )}
      <span className="key-won">
        <i />
        {t('col_kills', 'Kills')}
      </span>
      <span className="key-lost">
        <i />
        {t('col_deaths', 'Deaths')}
      </span>
      <Help text={help} />
    </div>
  )
}

export function MapZoom({ onIn, onOut, onReset, t }: { onIn: () => void; onOut: () => void; onReset: () => void; t: Translate }) {
  const actions: Array<[IconName, string, () => void]> = [
    ['plus', t('map_zoom_in', 'Zoom in'), onIn],
    ['minus', t('map_zoom_out', 'Zoom out'), onOut],
    ['rotate-ccw', t('map_reset_view', 'Reset view'), onReset],
  ]
  return (
    <div className="map-overlay map-zoom-controls">
      {actions.map(([icon, label, action]) => (
        <Button key={icon} scale="sm" aria-label={label} title={label} onClick={action}>
          <Icon name={icon} square />
        </Button>
      ))}
    </div>
  )
}

function Score({ kills, deaths, t }: { kills: number; deaths: number; t: Translate }) {
  return (
    <span className="place-score">
      <span className="up" title={t('col_kills', 'Kills')}>
        <Icon name="crosshair" size={12} />
        {kills}
      </span>
      <span className="down" title={t('col_deaths', 'Deaths')}>
        <Icon name="skull" size={12} />
        {deaths}
      </span>
    </span>
  )
}

/** Every place fought in, the busiest first; the bar shows how it went there. */
export function PlaceList({
  places,
  onPick,
  onOver,
  t,
}: {
  places: Matchup[]
  onPick: (name: string) => void
  onOver: (name: string | null) => void
  t: Translate
}) {
  return (
    <section className="panel map-side-panel">
      <div className="panel-head">
        <h3>{t('map_by_place', 'Where you fought')}</h3>
      </div>
      <ul className="place-list">
        {places.map((place) => (
          <li key={place.name}>
            <button type="button" onClick={() => onPick(place.name)} onMouseEnter={() => onOver(place.name)} onMouseLeave={() => onOver(null)}>
              <b>{place.name}</b>
              <Score kills={place.kills} deaths={place.deaths} t={t} />
              <span className="place-bar" aria-hidden="true">
                <i style={{ flexGrow: place.kills }} />
                <i style={{ flexGrow: place.deaths }} />
              </span>
            </button>
          </li>
        ))}
      </ul>
    </section>
  )
}

/** The duels of one place, each with its way into the replay. */
export function PlaceDuels({
  place,
  points,
  picked,
  data,
  onPick,
  onWatch,
  onBack,
  t,
}: {
  place: { name: string; kills: number; deaths: number }
  points: MapPoint[]
  picked: MapPoint | null
  data: MapData
  onPick: (point: MapPoint) => void
  onWatch: (point: MapPoint) => void
  onBack: () => void
  t: Translate
}) {
  return (
    <section className="panel map-side-panel">
      <div className="panel-head">
        <Button scale="sm" aria-label={t('map_all_zones', 'All places')} title={t('map_all_zones', 'All places')} onClick={onBack}>
          <Icon name="arrow-left" />
        </Button>
        <h3>{place.name}</h3>
        <Score kills={place.kills} deaths={place.deaths} t={t} />
      </div>
      <ul className="place-duels">
        {points.map((point, index) => (
          <li key={`${String(point.tick)}-${index}`} className={point.result === 'kill' ? 'won' : 'lost'}>
            <button type="button" aria-pressed={picked === point} onClick={() => onPick(point)}>
              <span className="duel-round">R{String(point.round)}</span>
              <KillFeed point={point} data={data} t={t} />
            </button>
            <Button
              scale="sm"
              title={t('map_watch', 'Watch in replay')}
              aria-label={`${t('map_watch', 'Watch in replay')}: R${String(point.round)}`}
              onClick={() => onWatch(point)}
            >
              <Icon name="play" size={12} />
            </Button>
          </li>
        ))}
      </ul>
    </section>
  )
}

export function PickedPanel({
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
  const rows: Array<[IconName, string, string]> = [
    ['hash', t('col_round', 'Round'), String(point.round ?? '—')],
    ['shield', t('col_side', 'Side'), String(point.my_side || '—')],
    ['map-pin', t('col_zone', 'Zone'), String(point.zone || '—')],
    ['ruler', t('col_distance', 'Distance'), point.distance != null ? `${fmtRatio(finiteOrNull(point.distance), 0)} u` : '—'],
  ]
  return (
    <section className="panel map-side-panel map-picked-panel">
      <div className="panel-head">
        <h3>{t('map_selected_event', 'Selected duel')}</h3>
        <Button scale="sm" aria-label={t('map_clear_selection', 'Clear')} title={t('map_clear_selection', 'Clear')} onClick={onClear}>
          <Icon name="x" />
        </Button>
      </div>
      <KillFeed point={point} data={data} t={t} />
      <dl className="map-detail-stats">
        {rows.map(([icon, label, value]) => (
          <div key={label}>
            <dt>
              <Icon name={icon} size={12} />
              {label}
            </dt>
            <dd>{value}</dd>
          </div>
        ))}
      </dl>
      <Button variant="primary" onClick={onWatch}>
        <Icon name="play" size={12} />
        {t('map_watch', 'Watch in replay')}
      </Button>
    </section>
  )
}
