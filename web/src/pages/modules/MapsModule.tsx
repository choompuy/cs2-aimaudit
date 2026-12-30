import { useState } from 'react'
import { useMapArtwork } from '../../lib/mapArtwork'
import { useTranslations } from '../../lib/i18n'
import { RowsTable } from '../../components/RowsTable'
import { MapCard } from '../../components/MapCard'
import { Select } from '../../components/Controls'
import { type DataRow, SectionTitle, num } from './shared'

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
  const [sort, setSort] = useState<'rating' | 'win_rate' | 'n'>('rating')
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
    sides: t('map_side_win_rate', 'CT / T win rate'),
    headshots: t('headshots', 'Headshots'),
    accuracy: t('col_accuracy', 'Accuracy'),
    opening: t('opening_win_rate', 'Opening win rate'),
    details: t('details', 'Details'),
  }
  const sorted = [...mapRows].filter((r) => (num(r.n) ?? 0) > 0).sort((a, b) => (num(b[sort]) ?? -Infinity) - (num(a[sort]) ?? -Infinity))
  const { status, artOf } = useMapArtwork(sorted.map((row) => String(row.map)))
  const dotsOf = (map: string) =>
    matches.flatMap((m) => {
      const value = num(m.rating)
      const score = Array.isArray(m.score) ? m.score.join(':') : ''
      return m.map === map && value != null
        ? [{ id: String(m.demo_id), value, title: `${String(m.played_at ?? '').slice(0, 10)} · ${score} · ${value.toFixed(2)}` }]
        : []
    })
  return (
    <>
      <section className="maps-overview">
        <div className="maps-overview-header">
          <h2>{t('dash_map_performance', 'Map performance')}</h2>
          <label>
            <span>{t('map_sort_label', 'Sort by')}</span>
            <Select scale="sm" value={sort} onChange={(event) => setSort(event.target.value as typeof sort)}>
              <option value="rating">{labels.rating}</option>
              <option value="win_rate">{labels.winRate}</option>
              <option value="n">{t('module_matches', 'Matches')}</option>
            </Select>
          </label>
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
              ctWin={num(r.ct_round_win)}
              tWin={num(r.t_round_win)}
              headshots={num(r.hs_pct)}
              accuracy={num(r.accuracy)}
              opening={num(r.open_win_pct)}
              dots={dotsOf(String(r.map))}
              ratingThresholds={ratingThresholds}
              winRateThresholds={winRateThresholds}
              labels={labels}
              sampleLabel={t('map_small_sample', 'Small sample · interpret carefully')}
              matchesLabel={t('module_matches', 'matches')}
            />
          ))}
        </div>
      </section>
      <section className="content-section">
        <SectionTitle title={t('maps_table', 'All map numbers')} />
        <RowsTable
          settingsKey="dashboard-map-performance"
          rows={mapRows}
          ratingBands={ratingBands}
          columns={[
            ['map', t('col_mmap', 'Map')],
            ['n', t('module_matches', 'Matches')],
            ['rating', t('col_rating', 'Rating')],
            ['win_rate', t('win_rate', 'Win rate')],
            ['kd', t('m_kd', 'K/D')],
            ['adr', t('col_adr', 'ADR')],
            ['kast', t('col_kast', 'KAST')],
            ['hs_pct', t('headshots', 'Headshots')],
            ['accuracy', t('m_acc', 'Accuracy')],
            ['open_win_pct', t('opening_win_rate', 'Opening win rate')],
          ]}
        />
      </section>
    </>
  )
}
