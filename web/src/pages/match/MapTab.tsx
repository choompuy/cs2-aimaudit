import { Input } from '../../components/Controls'
import { useState } from 'react'
import { fmtRatio } from '../../lib/fmt'
import { type Translate } from '../../lib/i18n'
import { RowsTable } from '../../components/RowsTable'
import { type MatchBundle, prettyMap } from './model'
import { Segmented } from './TeamTables'

function Toggle({ label, checked, onChange }: { label: string; checked: boolean; onChange: (value: boolean) => void }) {
  return (
    <label className="map-toggle">
      <Input type="checkbox" checked={checked} onChange={(event) => onChange(event.target.checked)} /> {label}
    </label>
  )
}

type MapData = MatchBundle['tabs']['map']

const finiteOrNull = (value: unknown) => (typeof value === 'number' && Number.isFinite(value) ? value : null)

export function MapPoints({ data, t }: { data: MatchBundle['tabs']['map']; t: Translate }) {
  const [show, setShow] = useState<'both' | 'kills' | 'deaths'>('both')
  const [lines, setLines] = useState(true)
  const [level, setLevel] = useState<'upper' | 'lower'>('upper')
  if (!data.has_positions)
    return <div className="state-panel">{t('map_no_positions', 'No kill/death position data is available for this match.')}</div>
  const points = data.points.filter((point) => show === 'both' || point.result === (show === 'kills' ? 'kill' : 'death'))
  const kills = data.points.filter((point) => point.result === 'kill').length
  const deaths = data.points.length - kills
  return (
    <section className="map-view-section">
      <div className="section-heading">
        <h2>
          {data.map ? prettyMap(data.map) : t('tab_map', 'Map')} · {t('map_kill_locations', 'Kill locations')}
        </h2>
        <span>
          {kills} {t('col_kills', 'kills')} · {deaths} {t('col_deaths', 'deaths')}
        </span>
      </div>
      <div className="map-controls">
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
      <div className="radar-frame">
        <svg
          viewBox={`0 0 ${data.radar_size} ${data.radar_size}`}
          role="img"
          aria-label={`${data.map ?? t('tab_map', 'Map')} ${t('map_kill_death_positions', 'kill and death positions')}`}
        >
          <RadarBackground data={data} />
          <PointMarkers points={points} data={data} level={level} lines={lines} t={t} />
        </svg>
      </div>
      {!data.radar_uri && (
        <div className="filter-note">
          {t('map_no_radar', 'No calibrated radar image is installed for this map. Positions are shown on a normalized coordinate grid.').replace(
            '{map}',
            data.map ?? '',
          )}
        </div>
      )}
      <MapLegend t={t} />
      <RowsTable
        settingsKey="match-map-points"
        rows={data.points}
        columns={[
          ['round', t('col_round', 'Round')],
          ['result', t('col_result', 'Result')],
          ['opponent_name', t('col_opponent', 'Opponent')],
          ['weapon', t('col_weapon', 'Weapon')],
          ['distance', t('col_distance', 'Distance')],
          ['zone', t('col_zone', 'Zone')],
        ]}
      />
    </section>
  )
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

// a kill / death pair per point: the killer as a circle, the opponent as a diamond
function PointMarkers({
  points,
  data,
  level,
  lines,
  t,
}: {
  points: MapData['points']
  data: MapData
  level: 'upper' | 'lower'
  lines: boolean
  t: Translate
}) {
  return (
    <>
      {points.map((point, index) => {
        const lower = level === 'lower'
        const myOn = !data.has_lower || Boolean(point.my_lower) === lower
        const oppOn = !data.has_lower || Boolean(point.opp_lower) === lower
        const color = point.result === 'kill' ? 'var(--secondary)' : 'var(--negative)'
        const mx = finiteOrNull(point.my_px),
          my = finiteOrNull(point.my_py),
          ox = finiteOrNull(point.opp_px),
          oy = finiteOrNull(point.opp_py)
        const title = `${t('col_round', 'Round')} ${String(point.round)} · ${t(point.result === 'kill' ? 'res_kill' : 'res_death', String(point.result))} · ${String(point.opponent_name ?? '?')} · ${String(point.weapon ?? '')} · ${fmtRatio(finiteOrNull(point.distance), 0)} u${point.headshot ? ` · ${t('col_hs', 'HS')}` : ''}`
        return (
          <g key={`${String(point.tick)}-${index}`}>
            {lines && myOn && oppOn && mx != null && my != null && ox != null && oy != null && (
              <line x1={mx} y1={my} x2={ox} y2={oy} stroke={color} strokeWidth="2" opacity=".65" />
            )}
            {myOn && mx != null && my != null && (
              <circle cx={mx} cy={my} r="11" fill={color} stroke="var(--surface-1)" strokeWidth="2">
                <title>{title}</title>
              </circle>
            )}
            {oppOn && ox != null && oy != null && (
              <polygon
                points={`${ox},${oy - 11} ${ox + 11},${oy} ${ox},${oy + 11} ${ox - 11},${oy}`}
                fill="var(--surface-1)"
                stroke={color}
                strokeWidth="3"
              >
                <title>{title}</title>
              </polygon>
            )}
          </g>
        )
      })}
    </>
  )
}

function MapLegend({ t }: { t: Translate }) {
  return (
    <div className="map-legend">
      <span>
        <i className="legend-circle" /> {t('col_player', 'Player')}
      </span>
      <span>
        <i className="legend-diamond" /> {t('col_opponent', 'Opponent')}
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
