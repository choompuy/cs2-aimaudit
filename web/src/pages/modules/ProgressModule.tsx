import { gradeOf, histogram, median } from '../../lib/stats'
import { PAGE_TRENDS } from '../../lib/dashboard'
import { fmtMetric, prettyMap } from '../../lib/cells'
import { fmtPct } from '../../lib/fmt'
import { useTranslations, type Translate } from '../../lib/i18n'
import { Peaks } from '../../components/Peaks'
import { RatingStems } from '../../components/RatingStems'
import { ShareBar } from '../../components/ShareBar'
import { RowsTable } from '../../components/RowsTable'
import { Columns, FormStrip, Panel, StatTiles, type StatItem } from '../../components/viz'
import { type DataRow, TrendSection, SectionTitle, obj, rows, num } from './shared'

export function ProgressModule({
  summary,
  trends,
  matches,
  more,
  ratingBands,
}: {
  summary?: DataRow
  trends: Record<string, DataRow[]>
  matches: DataRow[]
  more: Record<string, unknown>
  ratingBands?: [number, number, number]
}) {
  const { t } = useTranslations()
  return (
    <>
      <FormAndRecords more={more} t={t} />
      <section className="progress-rating-history">
        <SectionTitle
          help={t('help_progress_rating_history', 'Your rating match by match. The dashed line is 1.00.')}
          title={t('progress_rating_history', 'Rating history')}
        />
        <RatingStems
          empty={t('no_data', 'No data for the selected filters.')}
          stems={matches.flatMap((m) => {
            const rating = num(m.rating)
            return rating == null ? [] : [{ id: String(m.demo_id ?? ''), map: String(m.map ?? ''), date: String(m.played_at ?? ''), rating }]
          })}
        />
      </section>
      <RatingDistribution rows={trends.rating ?? []} bands={ratingBands} t={t} />
      <TrendSection values={summary?.cur} trends={trends} metrics={PAGE_TRENDS.progress.filter((metric) => metric !== 'rating')} />
      <MultikillsAndClutches more={more} t={t} />
      <MatchHistory matches={matches} ratingBands={ratingBands} t={t} />
    </>
  )
}

// the last results with the current streak, and the personal bests
function FormAndRecords({ more, t }: { more: Record<string, unknown>; t: Translate }) {
  const form = obj(more.form)
  const last = rows(form.last)
  const [streakKind, streakLen] = Array.isArray(form.streak) ? (form.streak as [string, number]) : [null, 0]
  const records = rows(more.records)
  const resultLabels = { win: t('form_w', 'W'), loss: t('form_l', 'L'), tie: t('form_d', 'D') }
  return (
    <div className="panel-grid">
      <Panel title={t('dash_form', 'Form')} aside={`${form.w ?? 0}–${form.l ?? 0}${form.t ? `–${form.t}` : ''}`}>
        <FormStrip
          labels={resultLabels}
          games={last.map((g, i) => ({
            key: String(g.demo_id ?? i),
            result: typeof g.result === 'string' ? g.result : null,
            title: `${prettyMap(g.map)} ${Array.isArray(g.score) ? g.score.join(':') : ''}`,
            href: g.demo_id ? `/match/${encodeURIComponent(String(g.demo_id))}/overview` : undefined,
          }))}
        />
        <StatTiles
          columns={2}
          items={[
            {
              key: 'streak',
              label: t('form_streak', 'Current streak'),
              value: `${streakLen ?? 0} ${streakKind === 'win' ? resultLabels.win : streakKind === 'loss' ? resultLabels.loss : ''}`,
              tone: streakKind === 'win' ? 'positive' : streakKind === 'loss' ? 'negative' : null,
            },
            { key: 'best', label: t('dash_rec_win_streak', 'Longest win streak'), value: String(form.best_streak ?? 0), tone: 'accent' },
          ]}
        />
      </Panel>
      <Panel title={t('dash_records', 'Personal bests')}>
        <StatTiles
          columns={2}
          items={records.map((r): StatItem => ({
            key: String(r.id),
            label: t(`dash_rec_${r.id}`, String(r.id)),
            value: r.id === 'win_streak' ? String(r.value) : fmtMetric(String(r.id), num(r.value) ?? NaN),
            sub: r.map ? prettyMap(r.map) : undefined,
          }))}
        />
      </Panel>
    </div>
  )
}

function MultikillsAndClutches({ more, t }: { more: Record<string, unknown>; t: Translate }) {
  const multi = obj(more.multikills)
  const mk = obj(multi.k)
  const mRounds = num(multi.rounds) ?? 0
  return (
    <div className="panel-grid">
      <Panel
        help={t('help_progress_multikills', 'Rounds by the number of your kills in them.')}
        title={t('progress_multikills', 'Multikills')}
        aside={`${mRounds} ${t('dc_rounds_n', 'rounds')}`}
      >
        <Peaks
          items={['1', '2', '3', '4', '5'].map((k) => ({
            label: `${k}K`,
            value: num(mk[k]) ?? 0,
            title: mRounds ? fmtPct(((num(mk[k]) ?? 0) / mRounds) * 100, 1) : undefined,
          }))}
        />
      </Panel>
      <Panel
        help={t('help_progress_clutches', 'Rounds where you were the last one alive against several, and how many you won.')}
        title={t('progress_clutches', 'Clutches')}
      >
        <ShareBar
          ariaTemplate={t('clutch_bar_aria', '{label}: {share} of clutches, won {wr}')}
          segments={rows(more.clutches).map((r, i) => ({
            key: String(r.x),
            label: `1v${r.x}`,
            tone: (['me', 'opp', 'simultaneous'] as const)[i % 3],
            n: r.att,
            wins: r.won,
            wr: r.pct,
          }))}
        />
      </Panel>
    </div>
  )
}

function MatchHistory({ matches, ratingBands, t }: { matches: DataRow[]; ratingBands?: [number, number, number]; t: Translate }) {
  return (
    <section className="content-section">
      <SectionTitle title={t('progress_match_history', 'Match history')} />
      <RowsTable
        settingsKey="dashboard-match-history"
        rows={matches}
        ratingBands={ratingBands}
        columns={[
          ['played_at', t('date', 'Date')],
          ['map', t('col_mmap', 'Map')],
          ['result', t('col_result', 'Result')],
          ['score', t('score', 'Score')],
          ['rating', t('col_rating', 'Rating')],
          ['kills', t('col_kills', 'Kills')],
          ['deaths', t('col_deaths', 'Deaths')],
          ['kd', t('m_kd', 'K/D')],
          ['adr', t('col_adr', 'ADR')],
          ['hs_pct', t('headshots', 'Headshots')],
        ]}
      />
    </section>
  )
}

function RatingDistribution({ rows: history, bands, t }: { rows: DataRow[]; bands?: [number, number, number]; t: Translate }) {
  const [excellent, good, bad] = bands ?? [1.4, 1.1, 0.9]
  const values = history.flatMap((row) => num(row.value) ?? [])
  const bins = histogram(values, 0.2, 2.4)
  const middle = median(values)
  return (
    <Panel
      help={t('help_rating_distribution', 'How many matches fall into each rating range.')}
      title={t('rating_distribution', 'Rating distribution')}
      aside={`${values.length} ${t('module_matches', 'matches')} · ${t('median', 'median')} ${middle?.toFixed(2) ?? '—'}`}
    >
      <Columns
        height={160}
        empty={t('no_data', 'No data for the selected filters.')}
        items={bins.map((bin) => ({
          key: String(bin.from),
          label: bin.from.toFixed(1),
          value: bin.count,
          text: bin.count ? String(bin.count) : '',
          title: `${bin.from.toFixed(1)}–${(bin.from + 0.2).toFixed(1)}: ${bin.count}`,
          grade: gradeOf(bin.from + 0.1, { best: 'high', bands: [excellent, good, bad] }),
        }))}
      />
    </Panel>
  )
}
