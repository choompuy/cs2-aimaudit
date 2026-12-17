import { useTranslations } from '../../lib/i18n'
import { RowsTable } from '../../components/RowsTable'
import { MapCard } from '../../components/MapCard'
import { type DataRow, SectionTitle, num } from './shared'

export function MapsModule({
  rows: mapRows,
  ratingBands,
  winRateBands,
}: {
  rows: DataRow[]
  ratingBands?: [number, number, number]
  winRateBands?: [number, number, number]
}) {
  const { t } = useTranslations()
  const rating = ratingBands ?? [1.4, 1.1, 0.9]
  const winRate = winRateBands ?? [60, 50, 40]
  const ratingThresholds = { excellent: rating[0], good: rating[1], bad: rating[2] }
  const winRateThresholds = { good: winRate[1], bad: winRate[2] }
  const labels = {
    excellent: t('grade_excellent', 'Excellent'),
    good: t('grade_good', 'Good'),
    normal: t('grade_normal', 'Average'),
    poor: t('grade_poor', 'Needs work'),
    rating: t('col_rating', 'Rating'),
    winRate: t('win_rate', 'Win rate'),
    kd: t('m_kd', 'K/D'),
    adr: t('col_adr', 'ADR'),
    sides: t('map_side_win_rate', 'CT / T win rate'),
  }
  const best = [...mapRows].filter((r) => (num(r.n) ?? 0) > 0).sort((a, b) => (num(b.rating) ?? -Infinity) - (num(a.rating) ?? -Infinity))
  return (
    <>
      <div className="map-cards">
        {best.map((r) => (
          <MapCard
            key={String(r.map)}
            map={String(r.map)}
            matches={num(r.n) ?? 0}
            rating={num(r.rating)}
            winRate={num(r.win_rate)}
            kd={num(r.kd)}
            adr={num(r.adr)}
            ctWin={num(r.ct_round_win)}
            tWin={num(r.t_round_win)}
            ratingThresholds={ratingThresholds}
            winRateThresholds={winRateThresholds}
            labels={labels}
            sampleLabel={t('map_small_sample', 'Small sample · interpret carefully')}
            matchesLabel={t('module_matches', 'matches')}
          />
        ))}
      </div>
      <section className="content-section">
        <SectionTitle title={t('maps_performance', 'Map performance')} />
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
