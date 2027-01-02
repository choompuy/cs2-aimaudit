import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { PointMarkers, RadarBackground, zoneStats, type MarkerRole } from '../../components/map/radar'
import { useMapViewport } from '../../components/map/useMapViewport'
import { Button } from '../../components/Controls'
import { Icon } from '../../components/Icon'
import { type Translate } from '../../lib/i18n'
import { byPlace } from './lobby'
import { KillFeed, MapLegend, MapZoom, PickedPanel, PlaceDuels, PlaceList, ZoneMarker, type MapData, type MapPoint } from './mapParts'
import { type MatchBundle, prettyMap } from './model'
import { MovementHeatmap } from './MovementHeatmap'
import { useReplayTarget } from './replayTarget'
import { Segmented } from './TeamTables'

type Replay = MatchBundle['tabs']['duels']['replay']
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
  const [links, setLinks] = useState(true)
  const [mode, setMode] = useState<'places' | 'points'>('places')
  const [level, setLevel] = useState<'upper' | 'lower'>('upper')
  const [side, setSide] = useState<'all' | 'CT' | 'T'>('all')
  const [place, setPlace] = useState<string | null>(null)
  const [over, setOver] = useState<string | null>(null)
  const [picked, setPicked] = useState<MapPoint | null>(null)
  const [listHover, setListHover] = useState<MapPoint | null>(null)
  const [hover, setHover] = useState<{ point: MapPoint; role: MarkerRole; x: number; y: number } | null>(null)
  const viewport = useMapViewport(data.radar_size)
  const { frame } = viewport
  const navigate = useNavigate()
  const openReplay = useReplayTarget((state) => state.open)
  useEffect(() => {
    setPicked(null)
    setListHover(null)
  }, [side, show, level, place])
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
  // a duel hovered in the side list highlights on the radar only while it is drawn
  const radarActive = hover?.point ?? (listHover && marked.includes(listHover) ? listHover : null)
  const kills = scoped.filter((point) => point.result === 'kill').length
  const deaths = scoped.filter((point) => point.result === 'death').length
  const watch = (point: MapPoint) => {
    const go = replay[String(point.tick)]
    if (go) {
      openReplay(go)
      navigate(`/match/${encodeURIComponent(demoId)}/replay`)
    }
  }
  const reset = () => {
    viewport.reset()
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
        <label className="map-check">
          <input type="checkbox" checked={links} onChange={(event) => setLinks(event.target.checked)} />
          {t('map_link_killer_victim', 'Link player and opponent positions')}
        </label>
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
            viewBox={viewport.viewBox}
            role="img"
            onClick={(e) => {
              if ((e.target as Element).closest('[data-map-marker]')) return
              setPlace(null)
              setPicked(null)
              setHover(null)
            }}
            aria-label={`${data.map ?? t('tab_map', 'Map')} ${t('map_kill_death_positions', 'kill and death positions')}`}
            {...viewport.svgProps}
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
                lines={links}
                active={radarActive}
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
          <MapZoom onIn={() => viewport.zoomBy(1.25)} onOut={() => viewport.zoomBy(0.8)} onReset={reset} t={t} />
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
              onBack={() => {
                setPlace(null)
                setListHover(null)
              }}
              onHover={setListHover}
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
