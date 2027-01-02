import { useMemo, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { api } from '../lib/api'
import { useTranslations } from '../lib/i18n'
import { dashboardFilterKey, useDashboardFilterParams } from '../lib/params'
import { useDashboardBundle } from '../lib/dashboard'
import { useMapArtwork, type MapArtwork } from '../lib/mapArtwork'
import { prettyMap } from '../lib/cells'
import { fmtPct, fmtRatio } from '../lib/fmt'
import { isNumber } from '../lib/stats'
import { PageHeader } from '../components/PageHeader'
import { DashboardControls, DashboardFilters } from '../components/DashboardControls'
import { PendingStats } from '../components/PendingStats'
import { ScopeLine } from '../components/ScopeLine'
import { Icon } from '../components/Icon'
import { MapIcon } from '../components/MapIcon'
import { Panel, FormStrip } from '../components/viz'
import { Segmented } from './match/TeamTables'
import { useReplayTarget } from './match/replayTarget'
import { PointMarkers, RadarBackground, zoneStats, type MarkerRole } from '../components/map/radar'
import { useMapViewport } from '../components/map/useMapViewport'
import { KillFeed, MapLegend, MapZoom, PickedPanel, PlaceDuels, ZoneMarker, type MapPoint, type MapViewData } from '../components/map/mapParts'
import {
  deathReasons,
  olderHalf,
  placeStats,
  placeTrend,
  problemPlaces,
  replayGo,
  strongPlaces,
  type DeathReason,
  type MapPointRow,
  type PlaceStat,
  type PlaceThresholds,
} from '../lib/mapStats'
import { type DataRow } from './modules/shared'

interface MapMatch {
  demo_id: string
  date: string | null
  result: string | null
  score: number[] | null
  rating: number | null
}

interface MapPositions extends MapViewData {
  map: string
  player: string | null
  player_name?: string
  scope: { kinds: string[]; last_n: number | null; from: string | null; to: string | null }
  counts: { matches: number; rounds: number; duels: number }
  thresholds: PlaceThresholds
  matches: MapMatch[]
}

interface MapsBundle {
  by_map?: DataRow[]
  counts?: { matches: number; rounds: number; duels: number; pending?: number }
  scope?: { kinds: string[]; last_n: number | null; from: string | null; to: string | null }
}

const RESULT_KEYS: Record<string, [string, string]> = { win: ['form_w', 'W'], loss: ['form_l', 'L'], tie: ['form_d', 'D'] }

/** One map over the selected window: the match tab's radar, but every duel of
 *  every match of this map - where the duels are won and lost, and why. */
export function MapDetailPage() {
  const { map = '' } = useParams()
  const { params } = useDashboardFilterParams()
  const filterKey = dashboardFilterKey(params)
  const { t, language } = useTranslations()
  const positions = useQuery({
    queryKey: ['map-positions', filterKey, language, map],
    queryFn: () => api<MapPositions>(`/api/dashboard/maps/positions?${filterKey}&map=${encodeURIComponent(map)}&lang=${language}`),
    enabled: Boolean(map),
    placeholderData: (previous) => previous,
  })
  // the card row of the same window: rating and the CT/T round shares
  const bundle = useDashboardBundle<MapsBundle>(filterKey, language, 'maps')
  const data = positions.data
  const { status, artOf } = useMapArtwork(map ? [map] : [])

  return (
    <>
      <div className="match-back">
        <Link to="/maps">
          <Icon name="arrow-left" size={14} /> {t('map_all_maps', 'All maps')}
        </Link>
      </div>
      <PageHeader
        title={prettyMap(map)}
        description={t('maps_detail_caption', 'Every duel on this map in the selected window, on one radar.')}
        trailing={<DashboardControls bundle={bundle.data as never} />}
      />
      <DashboardFilters bundle={bundle.data as never} groups={['side']} />
      {positions.isLoading && <div className="state-panel">{t('loading_dashboard', 'Loading dashboard data…')}</div>}
      {positions.error && <div className="state-panel state-error">{positions.error.message}</div>}
      {bundle.data?.counts?.pending ? <PendingStats pending={bundle.data.counts.pending} filterKey={filterKey} /> : null}
      {data && (
        <MapDetail
          data={data}
          mapRow={bundle.data?.by_map?.find((row) => row.map === map)}
          t={t}
          artwork={artOf(map)}
          artworkMissing={status === 'missing'}
        />
      )}
    </>
  )
}

function MapDetail({
  data,
  mapRow,
  t,
  artwork,
  artworkMissing,
}: {
  data: MapPositions
  mapRow: DataRow | undefined
  t: ReturnType<typeof useTranslations>['t']
  artwork: MapArtwork | undefined
  artworkMissing: boolean
}) {
  const navigate = useNavigate()
  const openReplay = useReplayTarget((state) => state.open)
  const [view, setView] = useState<'places' | 'points' | 'density'>('places')
  const [show, setShow] = useState<'both' | 'kills' | 'deaths'>('both')
  const [links, setLinks] = useState(true)
  const [level, setLevel] = useState<'upper' | 'lower'>('upper')
  const [place, setPlace] = useState<string | null>(null)
  const [over, setOver] = useState<string | null>(null)
  const [picked, setPicked] = useState<MapPoint | null>(null)
  const [listHover, setListHover] = useState<MapPoint | null>(null)
  const [hover, setHover] = useState<{ point: MapPoint; role: MarkerRole; x: number; y: number } | null>(null)
  const viewport = useMapViewport(data.radar_size)
  const { frame } = viewport

  const points = data.points as MapPointRow[]
  const scoped = useMemo(() => points.filter((point) => show === 'both' || point.result === (show === 'kills' ? 'kill' : 'death')), [points, show])
  const stats = useMemo(() => placeStats(scoped, data.thresholds), [scoped, data.thresholds])
  // verdicts describe the whole sample: the kills/deaths switch must not flip them
  const verdictStats = useMemo(() => placeStats(points, data.thresholds), [points, data.thresholds])
  const verdictOf = (name: string) => verdictStats.find((s) => s.name === name)?.verdict ?? 'even'
  // sidebar rows keep the filtered numbers but wear the unfiltered verdict
  const listStats = useMemo(() => stats.map((s) => ({ ...s, verdict: verdictOf(s.name) })), [stats, verdictStats])
  const oldIds = useMemo(() => olderHalf(data.matches), [data.matches])
  const trends = useMemo(() => {
    const map = new Map<string, number | null>()
    for (const stat of stats) {
      const list = scoped.filter((p) => (strOf(p.zone) || strOf(p.place)) === stat.name)
      map.set(stat.name, placeTrend(list, oldIds))
    }
    return map
  }, [stats, scoped, oldIds])
  const problems = useMemo(() => problemPlaces(verdictStats), [verdictStats])
  const strengths = useMemo(() => strongPlaces(verdictStats), [verdictStats])
  const activeStat = stats.find((s) => s.name === place) ?? null
  const placePoints = useMemo(
    () => (activeStat ? scoped.filter((p) => (strOf(p.zone) || strOf(p.place)) === activeStat.name) : []),
    [scoped, activeStat],
  )
  const zones = useMemo(() => zoneStats(scoped as MapPoint[]), [scoped])
  const activeZone = zones.find((z) => z.name === place)
  const inPlace = placePoints as MapPoint[]
  const marked = activeZone ? inPlace : view === 'points' ? (scoped as MapPoint[]) : []
  // a duel hovered in the side list highlights on the radar only while it is drawn
  const radarActive = hover?.point ?? (listHover && marked.includes(listHover) ? listHover : null)

  if (!data.has_positions)
    return <div className="state-panel">{t('maps_no_positions', 'No kill/death position data for this map in the selected window.')}</div>

  const watch = (point: MapPoint) => {
    const go = replayGo(point, data.player)
    const demoId = typeof point.demo_id === 'string' ? point.demo_id : ''
    if (go && demoId) {
      openReplay(go)
      navigate(`/match/${encodeURIComponent(demoId)}/replay`)
    }
  }
  const reset = () => {
    viewport.reset()
    setPlace(null)
    setListHover(null)
  }
  const pickPlace = (name: string) => {
    setPlace(place === name ? null : name)
    setPicked(null)
    setListHover(null)
  }

  const wins = data.matches.filter((m) => m.result === 'win').length
  const losses = data.matches.filter((m) => m.result === 'loss').length
  const ties = data.matches.filter((m) => m.result === 'tie').length
  const decided = wins + losses
  const winRate = decided ? (wins / decided) * 100 : null
  const rating =
    isNumber(mapRow?.rating) || (typeof mapRow?.rating === 'number' && Number.isFinite(mapRow.rating))
      ? Number(mapRow?.rating)
      : (() => {
          const values = data.matches.map((m) => m.rating).filter((v): v is number => typeof v === 'number' && Number.isFinite(v))
          return values.length ? values.reduce((a, b) => a + b, 0) / values.length : null
        })()

  return (
    <>
      <header className={`match-hero none${artwork?.background ? ' match-hero--scene' : ''}`}>
        {artwork?.background && <div className="match-hero-bg" style={{ backgroundImage: `url(${artwork.background})` }} />}
        <div className="match-hero-main">
          <h1 className="map-identity">
            <MapIcon src={artwork?.icon} />
            {prettyMap(data.map)}
            <small>
              {data.counts.matches} {t('module_matches', 'matches')} · {data.counts.rounds} {t('module_rounds', 'rounds')}
            </small>
          </h1>
          <div className="map-hero-stats">
            <span className="map-hero-wld">
              <b className="up">{wins}</b>
              <i>–</i>
              <b className="down">{losses}</b>
              {ties > 0 && (
                <>
                  <i>–</i>
                  <b>{ties}</b>
                </>
              )}
            </span>
            <span title={t('dash_win_rate', 'Win rate')}>{winRate == null ? '—' : fmtPct(winRate, 0)}</span>
            <span title={t('col_round_win', 'Rounds won')}>
              {isNumber(mapRow?.ct_round_win) || isNumber(mapRow?.t_round_win)
                ? `${fmtPct(Number(mapRow?.ct_round_win), 0)} / ${fmtPct(Number(mapRow?.t_round_win), 0)}`
                : '—'}
            </span>
            <span title={t('dash_rating', 'Rating')}>{rating == null ? '—' : fmtRatio(rating, 2)}</span>
          </div>
          <FormStrip
            labels={{
              win: t(...RESULT_KEYS.win),
              loss: t(...RESULT_KEYS.loss),
              tie: t(...RESULT_KEYS.tie),
            }}
            games={[...data.matches].reverse().map((m, i) => ({
              key: m.demo_id || String(i),
              result: m.result === 'win' ? 'win' : m.result === 'loss' ? 'loss' : m.result === 'tie' ? 'tie' : null,
              title: `${String(m.date ?? '').slice(0, 10)} · ${Array.isArray(m.score) ? m.score.join(':') : ''}`,
              href: m.demo_id ? `/match/${encodeURIComponent(m.demo_id)}/overview` : undefined,
            }))}
          />
        </div>
      </header>
      <ScopeLine bundle={{ counts: data.counts, scope: data.scope }} t={t} />
      {data.counts.matches > 0 && data.counts.matches < 3 && (
        <p className="filter-note">{t('map_small_sample', 'Small sample · interpret carefully')}</p>
      )}
      {artworkMissing && <p className="map-artwork-status">{t('map_artwork_missing', 'Map artwork has not been downloaded.')}</p>}

      <div className="map-controls">
        <Segmented
          value={view}
          onChange={(value) => {
            setView(value)
            setPlace(null)
            setPicked(null)
            setListHover(null)
          }}
          options={[
            ['places', t('map_by_places', 'By place')],
            ['points', t('map_by_points', 'Every duel')],
            ['density', t('map_view_density', 'Density')],
          ]}
        />
        <Segmented
          value={show}
          onChange={(value) => {
            setShow(value)
            setPlace(null)
            setPicked(null)
            setListHover(null)
          }}
          options={[
            ['both', t('res_both', 'Both')],
            ['kills', t('col_kills', 'Kills')],
            ['deaths', t('col_deaths', 'Deaths')],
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
        {view !== 'density' && (
          <label className="map-check">
            <input type="checkbox" checked={links} onChange={(event) => setLinks(event.target.checked)} />
            {t('map_link_killer_victim', 'Link player and opponent positions')}
          </label>
        )}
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
            aria-label={`${prettyMap(data.map)} ${t('map_kill_death_positions', 'kill and death positions')}`}
            {...viewport.svgProps}
          >
            <RadarBackground data={data} />
            {view === 'places' &&
              zones.map((zone) => (
                <ZoneMarker
                  key={zone.name}
                  zone={zone}
                  state={zone.name === place ? 'selected' : zone.name === over ? 'over' : activeZone ? 'dim' : ''}
                  tone={verdictOf(zone.name)}
                  onPick={() => pickPlace(zone.name)}
                  onOver={setOver}
                />
              ))}
            {view === 'density' && <DensityLayer points={scoped} level={level} hasLower={data.has_lower} />}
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
            points={view !== 'places'}
            verdicts={view === 'places'}
            help={
              view === 'places' && !activeZone
                ? t(
                    'map_howto_places',
                    'A circle is a place you fought in: its name and kills–deaths. The ring is split between your kills (green) and deaths (red). Click a circle to see the duels.',
                  )
                : view === 'density'
                  ? t(
                      'map_howto_density',
                      'Soft circles mark where your kills (green) and deaths (red) happened. Click a duel in the list to inspect it.',
                    )
                  : t('map_howto_points', 'The dot is you, the triangle the opponent, the line joins the two. Click a duel for details.')
            }
            t={t}
          />
          {hover && (
            <div className="map-point-tooltip" role="tooltip" style={{ left: hover.x, top: hover.y }}>
              <KillFeed point={hover.point} data={data} t={t} />
              <span>
                {t('col_round', 'Round')} {String(hover.point.round)} · {String(hover.point.my_side || '—')} ·{' '}
                {String(hover.point.zone || hover.point.place || '—')}
              </span>
            </div>
          )}
        </div>
        <aside className="map-analysis-sidebar">
          {picked && <PickedPanel point={picked} data={data} t={t} onClear={() => setPicked(null)} onWatch={() => watch(picked)} />}
          {activeStat ? (
            <PlaceDuels
              place={activeStat}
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
            <PlaceStatsList stats={listStats} trends={trends} onPick={pickPlace} onOver={setOver} t={t} />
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

      <div className="map-verdict-grid">
        <Panel title={t('map_problems', 'What to fix')} help={t('map_problems_help', 'Places where your win rate is clearly below the map average.')}>
          <PlaceVerdictCards
            places={problems}
            pointsOf={(name) => scoped.filter((p) => (strOf(p.zone) || strOf(p.place)) === name)}
            allPoints={scoped}
            thresholds={data.thresholds}
            trends={trends}
            t={t}
          />
        </Panel>
        <Panel
          title={t('map_strengths', 'What works')}
          help={t('map_strengths_help', 'Places where your win rate is clearly above the map average.')}
        >
          <PlaceVerdictCards
            places={strengths}
            pointsOf={(name) => scoped.filter((p) => (strOf(p.zone) || strOf(p.place)) === name)}
            allPoints={scoped}
            thresholds={data.thresholds}
            trends={trends}
            t={t}
            positive
          />
        </Panel>
      </div>
    </>
  )
}

const strOf = (v: unknown) => (typeof v === 'string' ? v : '')

/** Soft translucent circles where the kills and the deaths happened. */
function DensityLayer({ points, level, hasLower }: { points: MapPointRow[]; level: 'upper' | 'lower'; hasLower: boolean }) {
  const lower = level === 'lower'
  return (
    <g className="map-density">
      {points.map((point, index) => {
        const x = typeof point.my_px === 'number' ? point.my_px : null
        const y = typeof point.my_py === 'number' ? point.my_py : null
        if (x == null || y == null) return null
        if (hasLower && Boolean(point.my_lower) !== lower) return null
        return (
          <circle
            key={`${String(point.demo_id)}-${String(point.tick)}-${index}`}
            cx={x}
            cy={y}
            r="34"
            className={point.result === 'kill' ? 'density-kill' : 'density-death'}
          />
        )
      })}
    </g>
  )
}

/** The place list of the detail page: the shared row shape plus the verdict,
 *  the duel count and the half-sample trend. */
function PlaceStatsList({
  stats,
  trends,
  onPick,
  onOver,
  t,
}: {
  stats: PlaceStat[]
  trends: Map<string, number | null>
  onPick: (name: string) => void
  onOver: (name: string | null) => void
  t: ReturnType<typeof useTranslations>['t']
}) {
  if (!stats.length) return <div className="panel-empty">{t('map_no_places', 'No named places in this sample.')}</div>
  return (
    <section className="panel map-side-panel">
      <div className="panel-head">
        <h3>{t('map_by_place', 'Where you fought')}</h3>
      </div>
      <ul className="place-list">
        {stats.map((stat) => (
          <li key={stat.name}>
            <button
              type="button"
              className={
                stat.verdict === 'problem'
                  ? 'verdict-problem'
                  : stat.verdict === 'good'
                    ? 'verdict-good'
                    : stat.verdict === 'low'
                      ? 'verdict-low'
                      : undefined
              }
              onClick={() => onPick(stat.name)}
              onMouseEnter={() => onOver(stat.name)}
              onMouseLeave={() => onOver(null)}
            >
              <b>{stat.name}</b>
              <PlaceVerdictChip stat={stat} trend={trends.get(stat.name) ?? null} t={t} />
              <span className="place-score">
                <span className="up" title={t('col_kills', 'Kills')}>
                  <Icon name="crosshair" size={12} />
                  {stat.kills}
                </span>
                <span className="down" title={t('col_deaths', 'Deaths')}>
                  <Icon name="skull" size={12} />
                  {stat.deaths}
                </span>
              </span>
              <span className="place-bar" aria-hidden="true">
                <i style={{ flexGrow: stat.kills }} />
                <i style={{ flexGrow: stat.deaths }} />
              </span>
              <span className="place-meta">
                {stat.n} {t('map_duels_n', 'duels')}
                {stat.p != null && ` · ${fmtPct(stat.p * 100, 0)}`}
              </span>
            </button>
          </li>
        ))}
      </ul>
    </section>
  )
}

function PlaceVerdictChip({ stat, trend, t }: { stat: PlaceStat; trend: number | null; t: ReturnType<typeof useTranslations>['t'] }) {
  const label =
    stat.verdict === 'problem'
      ? t('map_verdict_problem', 'Losing')
      : stat.verdict === 'good'
        ? t('map_verdict_good', 'Winning')
        : stat.verdict === 'low'
          ? t('map_verdict_low', 'Few duels')
          : null
  if (!label && !trend) return null
  return (
    <span className={`place-verdict verdict-${stat.verdict}`}>
      {label}
      {trend != null && (
        <em
          className={trend > 0 ? 'up' : 'down'}
          title={t('map_trend_help', 'Win-rate change between the older and newer half of the sample, in points.')}
        >
          <Icon name={trend > 0 ? 'trending-up' : 'trending-down'} size={10} />
          {Math.abs(Math.round(trend))}
        </em>
      )}
    </span>
  )
}

const REASON_LABEL: Record<DeathReason, [string, string]> = {
  first: ['map_why_first', 'Opponent fires first'],
  flashed: ['map_why_flashed', 'You die flashed'],
  speed: ['map_why_speed', 'You shoot on the move'],
  alone: ['map_why_alone', 'You fight alone'],
  untraded: ['map_why_untraded', 'Deaths are not traded'],
  aim: ['map_why_aim', 'Aim is far from the head'],
}

const REASON_ADVICE: Record<DeathReason, [string, string]> = {
  first: ['map_fix_first', 'Check the angle with a prefire or peek under a flash.'],
  flashed: ['map_fix_flashed', 'Turn away or change the peek timing.'],
  speed: ['map_fix_speed', 'Stop before you shoot.'],
  alone: ['map_fix_alone', 'Hold the distance of a trade instead of peeking alone.'],
  untraded: ['map_fix_untraded', 'Peek together with a teammate.'],
  aim: ['map_fix_aim', 'Keep your crosshair at head level on this angle.'],
}

/** The problem / strength cards: the record, the trend and - for problems -
 *  the reasons the deaths there stand out, each with a fixed advice line. */
function PlaceVerdictCards({
  places,
  pointsOf,
  allPoints,
  thresholds,
  trends,
  t,
  positive = false,
}: {
  places: PlaceStat[]
  pointsOf: (name: string) => MapPointRow[]
  allPoints: MapPointRow[]
  thresholds: PlaceThresholds
  trends: Map<string, number | null>
  t: ReturnType<typeof useTranslations>['t']
  positive?: boolean
}) {
  if (!places.length)
    return (
      <div className="panel-empty">
        {t(
          positive ? 'map_no_strengths' : 'map_no_problems',
          positive ? 'No place stands out on the good side.' : 'No place stands out on the bad side.',
        )}
      </div>
    )
  return (
    <ul className="map-place-cards">
      {places.map((stat) => {
        const trend = trends.get(stat.name) ?? null
        const reasons = positive ? [] : deathReasons(pointsOf(stat.name), allPoints, thresholds)
        return (
          <li key={stat.name} className={`map-place-card verdict-${stat.verdict}`}>
            <header>
              <b>{stat.name}</b>
              <span className="place-score">
                <span className="up">
                  <Icon name="crosshair" size={12} />
                  {stat.kills}
                </span>
                <span className="down">
                  <Icon name="skull" size={12} />
                  {stat.deaths}
                </span>
              </span>
              {trend != null && (
                <em className={trend > 0 ? 'up' : 'down'}>
                  <Icon name={trend > 0 ? 'trending-up' : 'trending-down'} size={10} />
                  {Math.abs(Math.round(trend))} {t('map_pp', 'pts')}
                </em>
              )}
            </header>
            <p className="place-meta">
              {stat.n} {t('map_duels_n', 'duels')} · {stat.p != null ? fmtPct(stat.p * 100, 0) : '—'}
              {stat.p0 != null && ` · ${t('map_vs_map', 'map {p}').replace('{p}', fmtPct(stat.p0 * 100, 0))}`}
            </p>
            {reasons.length > 0 ? (
              <ul className="map-reasons">
                {reasons.map((reason) => (
                  <li key={reason}>
                    <b>{t(...REASON_LABEL[reason])}</b>
                    <span>{t(...REASON_ADVICE[reason])}</span>
                  </li>
                ))}
              </ul>
            ) : (
              !positive && <p className="place-meta">{t('map_no_reason', 'No single cause stands out - watch the duels in the replay.')}</p>
            )}
          </li>
        )
      })}
    </ul>
  )
}
