import { fmtPct } from '../../lib/fmt'
import { useMapArtwork } from '../../lib/mapArtwork'
import { useTranslations } from '../../lib/i18n'
import { MatchField } from '../../components/MatchField'
import { MapCard, type Visual } from '../../components/MapCard'
import { type DataRow, num } from './shared'

export function MapsModule({
  rows: mapRows,
  ratingBands,
  winRateBands,
  matches,
  lastN,
}: {
  rows: DataRow[]
  ratingBands?: [number, number, number]
  winRateBands?: [number, number, number]
  matches: DataRow[]
  /** the period of the page: every map is counted over this many of its own matches */
  lastN: number | null
}) {
  const { t } = useTranslations()
  const rating = ratingBands ?? [1.4, 1.1, 0.9]
  const winRate = winRateBands ?? [60, 50, 40]
  const ratingThresholds = { excellent: rating[0], good: rating[1], bad: rating[2] }
  const winRateThresholds = { excellent: winRate[0], good: winRate[1], bad: winRate[2] }
  const labels = {
    excellent: t('grade_excellent', 'Excellent'),
    good: t('grade_good', 'Good'),
    normal: t('grade_normal', 'Average'),
    poor: t('grade_poor', 'Needs work'),
    rating: t('col_rating', 'Rating'),
    winRate: t('win_rate', 'Win rate'),
    kd: t('m_kd', 'K/D'),
    adr: t('col_adr', 'ADR'),
    kast: t('col_kast', 'KAST'),
    win: t('form_w', 'W'),
    tie: t('form_d', 'D'),
    loss: t('form_l', 'L'),
    distribution: t('map_rating_spread', 'Matches by rating'),
    distributionHint: t('map_rating_spread_hint', 'Taller bar means more matches. Green is above 1.1, red below 0.9.'),
    vsAverage: t('map_vs_average', 'Compared with your average over all maps'),
  }
  // the player's average over all maps, weighted by matches
  const mean = (key: string) => {
    let sum = 0
    let weight = 0
    for (const row of mapRows) {
      const value = num(row[key])
      const n = num(row.n) ?? 0
      if (value != null) {
        sum += value * n
        weight += n
      }
    }
    return weight ? sum / weight : null
  }
  const average = { rating: mean('rating'), kd: mean('kd'), adr: mean('adr'), kast: mean('kast') }
  const visualsOf = (r: DataRow) => {
    const count = (key: string) => num(r[key]) ?? 0
    const share = (label: string, key: string): Visual => {
      const value = num(r[key])
      return { label, value, text: value == null ? '—' : fmtPct(value, 0) }
    }
    const versus = (label: string, key: string, other: string): Visual => ({
      label,
      value: count(key),
      against: count(other),
      text: `${count(key)} : ${count(other)}`,
    })
    const multiTop = Math.max(1, ...[2, 3, 4, 5].map((n) => count(`mk${n}`)))
    return [
      {
        title: t('map_group_rounds', 'Rounds'),
        rows: [share('CT', 'ct_round_win'), share('T', 't_round_win')],
      },
      {
        title: t('map_group_combat', 'Combat'),
        rows: [
          versus(t('map_kills_deaths', 'Kills : deaths'), 'kills', 'deaths'),
          versus(t('map_first_duels', 'First kills : first deaths'), 'first_kills', 'first_deaths'),
        ],
      },
      {
        title: t('map_group_aim', 'Aim'),
        rows: [share(t('col_accuracy', 'Accuracy'), 'accuracy'), share(t('headshots', 'Headshots'), 'hs_pct')],
      },
      {
        title: t('map_group_multi_short', 'Multi-kills'),
        rows: [2, 3, 4, 5].map((n) => ({
          label: `${n}K`,
          value: (count(`mk${n}`) / multiTop) * 100,
          text: String(count(`mk${n}`)),
        })),
      },
    ]
  }
  // most-played map first: the card order follows the match count
  const sorted = [...mapRows].filter((r) => (num(r.n) ?? 0) > 0).sort((a, b) => (num(b.n) ?? 0) - (num(a.n) ?? 0))
  const { status, artOf } = useMapArtwork(sorted.map((row) => String(row.map)))
  const ratingsOf = (map: string) =>
    matches.flatMap((m) => {
      const value = num(m.rating)
      return m.map === map && value != null ? [value] : []
    })
  return (
    <>
      <section className="maps-overview">
        <div className="maps-overview-header">
          <h2>{t('dash_map_performance', 'Map performance')}</h2>
        </div>
        {lastN != null && (
          <p className="table-hint">
            {t('maps_per_map_note', 'Each map is counted over its own last {n} matches, so a map played rarely is not judged by one game.').replace(
              '{n}',
              String(lastN),
            )}
          </p>
        )}
        {status === 'missing' && <p className="map-artwork-status">{t('map_artwork_missing', 'Map artwork has not been downloaded.')}</p>}
        {sorted.length === 0 && <p className="empty-state">{t('no_data', 'No data for the selected filters.')}</p>}
        <MatchField
          matches={matches.map((m) => ({
            id: String(m.demo_id ?? ''),
            map: String(m.map ?? ''),
            date: String(m.played_at ?? ''),
            result: String(m.result ?? ''),
            rating: num(m.rating),
          }))}
        />
        <div className="map-cards">
          {sorted.map((r) => (
            <MapCard
              key={String(r.map)}
              map={String(r.map)}
              artwork={artOf(String(r.map))}
              matches={num(r.n) ?? 0}
              rating={num(r.rating)}
              winRate={num(r.win_rate)}
              kd={num(r.kd)}
              adr={num(r.adr)}
              kast={num(r.kast)}
              record={[num(r.wins_n) ?? 0, num(r.ties_n) ?? 0, num(r.losses_n) ?? 0]}
              visuals={visualsOf(r)}
              average={average}
              ratings={ratingsOf(String(r.map))}
              ratingThresholds={ratingThresholds}
              winRateThresholds={winRateThresholds}
              labels={labels}
              matchesLabel={t('module_matches', 'matches')}
              to={`/maps/${encodeURIComponent(String(r.map))}`}
            />
          ))}
        </div>
      </section>
    </>
  )
}
