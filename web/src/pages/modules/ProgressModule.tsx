import { PAGE_TRENDS } from '../../lib/dashboard'
import { fmtMetric, prettyMap } from '../../lib/cells'
import { fmtPct } from '../../lib/fmt'
import { useTranslations, type Translate } from '../../lib/i18n'
import { RowsTable } from '../../components/RowsTable'
import { ProgressBar, type ProgressTone } from '../../components/ProgressBar'
import { gradeMetric, type GradeLevel } from '../../lib/grading'
import { Columns, FormStrip, Meters, Panel, StatTiles, type StatItem } from '../../components/viz'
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
        <SectionTitle title={t('progress_rating_history', 'Rating history')} />
        <TrendSection values={summary?.cur} trends={trends} metrics={['rating']} />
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
  const empty = t('no_data', 'No data for the selected filters.')
  const multi = obj(more.multikills)
  const mk = obj(multi.k)
  const mRounds = num(multi.rounds) ?? 0
  return (
    <div className="panel-grid">
      <Panel title={t('progress_multikills', 'Multikills')} aside={`${mRounds} ${t('dc_rounds_n', 'rounds')}`}>
        <Columns
          empty={empty}
          height={150}
          items={['1', '2', '3', '4', '5'].map((k) => ({
            key: k,
            label: `${k}K`,
            value: num(mk[k]),
            text: String(mk[k] ?? 0),
            title: mRounds ? fmtPct(((num(mk[k]) ?? 0) / mRounds) * 100, 1) : undefined,
            tone: Number(k) >= 3 ? ('accent' as const) : ('normal' as const),
          }))}
        />
      </Panel>
      <Panel title={t('progress_clutches', 'Clutches')}>
        <Meters
          empty={empty}
          max={100}
          items={rows(more.clutches).map((r) => ({
            key: String(r.x),
            label: `1v${r.x}`,
            value: num(r.pct),
            text: fmtPct(num(r.pct), 0),
            sub: `${r.won ?? 0}/${r.att ?? 0}`,
            tone: (num(r.won) ?? 0) > 0 ? ('positive' as const) : ('muted' as const),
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
  const counts: Record<GradeLevel, number> = { excellent: 0, good: 0, normal: 0, poor: 0 }
  let total = 0
  for (const row of history) {
    const value = num(row.value)
    if (value == null) continue
    const level = gradeMetric(value, { excellent, good, bad })
    if (level) {
      counts[level] += 1
      total += 1
    }
  }
  const bandsView: Array<{ level: GradeLevel; label: string }> = [
    { level: 'excellent', label: t('grade_excellent', 'Excellent') },
    { level: 'good', label: t('grade_good', 'Good') },
    { level: 'normal', label: t('grade_normal', 'Average') },
    { level: 'poor', label: t('grade_poor', 'Needs work') },
  ]
  return (
    <section className="rating-distribution">
      <header>
        <div>
          <span className="eyebrow">{t('progress_rating_tiers', 'RATING TIERS')}</span>
          <h2>{t('rating_distribution', 'Rating distribution')}</h2>
          <p>
            {t(
              'rating_distribution_note',
              'Your match-level HLTV Rating 1.0, grouped by the editable benchmark bands. This is not a FACEIT or Premier rank.',
            )}
          </p>
        </div>
        <strong>
          {total}
          <small> {t('module_matches', 'matches')}</small>
        </strong>
      </header>
      <div className="rating-distribution-grid">
        {bandsView.map(({ level, label }) => {
          const percent = total ? (counts[level] / total) * 100 : 0
          const tone: ProgressTone = level === 'excellent' ? 'gold' : level === 'good' ? 'positive' : level === 'poor' ? 'negative' : 'normal'
          return (
            <article className={`rating-distribution-item rating-${level}`} key={level}>
              <span>{label}</span>
              <strong>{counts[level]}</strong>
              <small>{total ? `${Math.round(percent)}%` : '—'}</small>
              <ProgressBar value={percent} tone={tone} />
            </article>
          )
        })}
      </div>
    </section>
  )
}
