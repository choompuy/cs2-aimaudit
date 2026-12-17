import { Link, useSearchParams } from 'react-router-dom'
import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { api, type DashboardBundle } from '../lib/api'
import { dashboardFilterKey } from '../lib/params'
import { useTranslations } from '../lib/i18n'
import { PageHeader } from '../components/PageHeader'
import { DashboardControls } from '../components/DashboardControls'
import { PendingStats } from '../components/PendingStats'
import { Sparkline } from '../components/Sparkline'
import { StatTile } from '../components/StatTile'
import { prettyMap } from '../lib/cells'
import type { GradeThresholds } from '../lib/grading'

type MetricId = 'rating' | 'kd' | 'adr' | 'kast' | 'win_rate'
interface TrendRow {
  value: number | null
  demo_id: string
  map: string
  date: string
  result: string
  score: [number, number] | null
}
interface DashboardData extends DashboardBundle {
  data?: Record<string, unknown> & { scores?: { aim?: number | null; utility?: number | null; impact?: number | null } }
}

const metrics: Array<{ id: MetricId; key: string; fallback: string; digits: number; suffix?: string }> = [
  { id: 'rating', key: 'dash_rating', fallback: 'Rating', digits: 2 },
  { id: 'kd', key: 'm_kd', fallback: 'K/D', digits: 2 },
  { id: 'adr', key: 'col_adr', fallback: 'ADR', digits: 0 },
  { id: 'kast', key: 'dash_kast', fallback: 'KAST', digits: 0, suffix: '%' },
  { id: 'win_rate', key: 'dash_win_rate', fallback: 'Win rate', digits: 0, suffix: '%' },
]

export function DashboardPage() {
  const [params] = useSearchParams()
  const filterKey = dashboardFilterKey(params)
  const { t, language } = useTranslations()
  const query = useQuery({
    queryKey: ['dashboard', 'bundle', filterKey, language],
    // one bundle serves every analytics page; imports and recomputes invalidate it
    staleTime: 60_000,
    gcTime: 5 * 60_000,
    // keep the old numbers on screen while a new filter loads
    placeholderData: keepPreviousData,
    queryFn: () => api<DashboardData>(`/api/dashboard/bundle?${filterKey}&lang=${language}`),
  })
  const summary = query.data?.summary

  return (
    <>
      <PageHeader
        title={t('dash_title', 'Dashboard')}
        description={t('dash_caption', 'Match history and performance overview')}
        trailing={
          <DashboardControls
            players={query.data?.players}
            selectedPlayer={query.data?.player ?? ''}
            maps={(query.data?.filter_options?.maps ?? []).map(prettyMap)}
            weapons={query.data?.filter_options?.weapons ?? []}
            weaponIcons={query.data?.filter_options?.weapon_icons}
            classes={query.data?.filter_options?.classes ?? []}
          />
        }
      />
      {query.isLoading && <div className="state-panel">{t('loading_dashboard', 'Loading dashboard data…')}</div>}
      {query.error && <div className="state-panel state-error">{query.error.message}</div>}
      {query.data && <PendingStats pending={query.data.counts?.pending ?? 0} filterKey={filterKey} />}
      {query.data && !summary && (
        <div className="state-panel">
          {t('dash_no_aggregates', 'No dashboard aggregates are available yet. Analyze one or more local demos first.')}
        </div>
      )}
      {query.data && summary && (
        <>
          {!query.data.player && (
            <div className="state-panel">
              {t('dash_no_player', 'No player selected. Analyze a demo or configure a Steam account to populate the dashboard.')}
            </div>
          )}
          <section className="metric-grid dashboard-metrics" aria-label="Performance summary">
            {metrics.map((metric, index) => (
              <MetricTile
                key={metric.id}
                id={metric.id}
                label={t(metric.key, metric.fallback)}
                value={summary.cur[metric.id]}
                delta={summary.delta?.[metric.id]}
                trend={query.data.trends?.[metric.id]}
                form={query.data.more?.form}
                t={t}
                digits={metric.digits}
                suffix={metric.suffix}
                matchesLabel={t('matches', 'matches')}
                openMatchLabel={t('dash_open_match', 'Open match')}
                resultLabel={(result) => t(`result_${result}`, result)}
                locale={language}
                colorIndex={index + 1}
                benchmarks={query.data.benchmarks?.metrics?.[metric.id]}
              />
            ))}
          </section>
          <article className="dashboard-profile-card">
            <div className="dashboard-section-head">
              <div>
                <span className="eyebrow">{t('dash_profile_label', 'SKILL PROFILE')}</span>
                <h2>{t('dash_scores', 'Performance profile')}</h2>
                <p>{t('dash_profile_caption', 'A quick balance of mechanics, utility and round impact.')}</p>
              </div>
            </div>
            <div className="score-grid">
              <Score label={t('nav_shooting', 'Aim')} value={query.data.data?.scores?.aim} />
              <Score label={t('nav_utility', 'Utility')} value={query.data.data?.scores?.utility} />
              <Score label={t('nav_impact', 'Impact')} value={query.data.data?.scores?.impact} />
            </div>
            <div className="reading-callout">
              <strong>{t('dash_reading_title', 'Period takeaway')}</strong>
              <p>{dashboardReading(summary, t)}</p>
            </div>
          </article>
          <section className="content-section insight-section">
            <div className="section-heading">
              <div>
                <span className="eyebrow">{t('dash_insight_label', 'MATCH REVIEW')}</span>
                <h2>{t('dash_focus_title', 'What to train')}</h2>
                <p>{t('dash_insight_caption', 'A short evidence-led plan from the selected matches.')}</p>
              </div>
            </div>
            {query.data.localized?.focus && (
              <article className="focus-card focus-feature">
                <div className="focus-symbol" aria-hidden="true">
                  <svg viewBox="0 0 48 48">
                    <circle cx="24" cy="24" r="15" />
                    <circle cx="24" cy="24" r="5" />
                    <path d="M24 2v10m0 24v10M2 24h10m24 0h10" />
                  </svg>
                </div>
                <div className="focus-copy">
                  <span>{t('dc_focus_of_week', 'Focus of the week')}</span>
                  <p>{query.data.localized.focus.text}</p>
                  <small>
                    {t('dash_train', 'Train:')} {query.data.localized.focus.hint_text}
                  </small>
                </div>
                {insightPath(query.data.localized.focus.chart, params) && (
                  <Link className="focus-cta" to={insightPath(query.data.localized.focus.chart, params)!}>
                    {t('dash_show_chart', 'Open analysis')} <b aria-hidden="true">↗</b>
                  </Link>
                )}
              </article>
            )}
            <div className="insight-grid">
              {(query.data.localized?.insights ?? []).map((insight, index) => (
                <article className={`insight-card ${insight.low ? 'low' : ''}`} key={`${insight.kind}-${index}`}>
                  <div className="insight-topline">
                    <span className="insight-index">{String(index + 1).padStart(2, '0')}</span>
                    <span className="insight-category">
                      {insight.low ? t('dash_sample_note', 'LOW SAMPLE') : t('dash_key_finding', 'KEY FINDING')}
                    </span>
                  </div>
                  <p>{insight.text}</p>
                  <div className="insight-footer">
                    <small>
                      {insight.low ? (
                        insight.low_n_text
                      ) : (
                        <>
                          {insight.sample_n ? <b>n={insight.sample_n}</b> : null}
                          {insight.hint_text ? ` · ${insight.hint_text}` : ''}
                        </>
                      )}
                    </small>
                    {!insight.low && insightPath(insight.chart, params) && (
                      <Link to={insightPath(insight.chart, params)!}>
                        {t('dash_show_chart', 'Open analysis')} <span aria-hidden="true">→</span>
                      </Link>
                    )}
                  </div>
                </article>
              ))}
            </div>
            {!query.data.localized?.focus && !query.data.localized?.insights.length && (
              <div className="empty-state">{t('dash_ins_none', 'Not enough data for training insights yet.')}</div>
            )}
          </section>
        </>
      )}
    </>
  )
}

function MetricTile({
  id,
  label,
  value,
  delta,
  trend,
  form,
  t,
  digits,
  suffix = '',
  matchesLabel,
  openMatchLabel,
  resultLabel,
  locale,
  benchmarks,
}: {
  id: MetricId
  label: string
  value: number | null | undefined
  delta: number | null | undefined
  trend?: TrendRow[]
  form?: { w: number; l: number; t: number }
  t: (key: string, fallback: string) => string
  digits: number
  suffix?: string
  matchesLabel: string
  openMatchLabel: string
  resultLabel: (result: string) => string
  locale: string
  colorIndex: number
  benchmarks?: { best: 'high' | 'low'; bands: [number, number, number] }
}) {
  const format = (n: number | null | undefined) => (n == null || !Number.isFinite(n) ? '—' : `${n.toFixed(digits)}${suffix}`)
  const points = (trend ?? [])
    .filter((point) => point.value != null && Number.isFinite(point.value))
    .map((point) => ({ ...point, map: prettyMap(point.map) }))
  const bands = benchmarks?.bands ?? defaultBands[id]
  const lowerIsBetter = benchmarks?.best === 'low'
  const [excellent, good, bad] = bands
  const thresholds: GradeThresholds = { bad, good, ...(id === 'rating' ? { excellent } : {}), lowerIsBetter }
  const labels = {
    excellent: t('grade_excellent', 'Excellent'),
    good: t('grade_good', 'Good'),
    normal: t('grade_normal', 'Average'),
    poor: t('grade_poor', 'Needs work'),
  }
  return (
    <StatTile
      label={label}
      value={format(value)}
      numericValue={value}
      thresholds={thresholds}
      lowerIsBetter={lowerIsBetter}
      labels={labels}
      delta={delta}
      deltaFormatter={(n) => `${n > 0 ? '+' : ''}${format(n)}`}
      deltaLabel={t('dash_vs_previous', 'vs previous period')}
      sampleLabel={`${points.length} ${matchesLabel}`}
      sparkline={
        <Sparkline
          points={points}
          openChartLabel={t('metric_chart_expand', 'Expand graph')}
          openMatchLabel={openMatchLabel}
          metricLabel={label}
          formatValue={format}
          resultLabel={resultLabel}
          locale={locale}
          closeLabel={t('metric_chart_close', 'Close chart')}
          helpText={t('metric_chart_help', 'Each point is one match. Select a match to inspect its details, then open it.')}
          matchesLabel={t('metric_chart_history', 'Match history')}
        />
      }
    >
      {id === 'win_rate' && <WinRateBreakdown form={form} t={t} />}
    </StatTile>
  )
}

const defaultBands: Record<MetricId, [number, number, number]> = {
  rating: [1.4, 1.1, 0.9],
  kd: [1.4, 1.0, 0.7],
  adr: [90, 75, 60],
  kast: [78, 70, 62],
  win_rate: [60, 50, 40],
}

function WinRateBreakdown({ form, t }: { form?: { w: number; l: number; t: number }; t: (key: string, fallback: string) => string }) {
  const counts = [
    { key: 'win', label: t('form_w', 'W'), value: form?.w ?? 0, tone: 'win' },
    { key: 'tie', label: t('form_d', 'D'), value: form?.t ?? 0, tone: 'tie' },
    { key: 'loss', label: t('form_l', 'L'), value: form?.l ?? 0, tone: 'loss' },
  ]
  const total = counts.reduce((sum, item) => sum + item.value, 0)
  return (
    <div className="winrate-breakdown" aria-label={counts.map((item) => `${item.label}: ${item.value}`).join(', ')}>
      <div className="winrate-stack" aria-hidden="true">
        {counts.map(
          (item) => item.value > 0 && <i key={item.key} className={item.tone} style={{ width: `${(item.value / Math.max(1, total)) * 100}%` }} />,
        )}
      </div>
      <div className="winrate-counts">
        {counts.map((item) => (
          <span key={item.key}>
            <i className={item.tone} />
            {item.label}
            <b>{item.value}</b>
          </span>
        ))}
      </div>
    </div>
  )
}

function dashboardReading(summary: NonNullable<DashboardData['summary']>, t: (key: string, fallback: string) => string): string {
  const deltas = summary.delta ?? {}
  const current = summary.cur ?? {}
  const candidates = [
    { id: 'rating', label: t('dash_rating', 'Rating'), value: deltas.rating, now: current.rating },
    { id: 'kd', label: t('m_kd', 'K/D'), value: deltas.kd, now: current.kd },
    { id: 'adr', label: t('col_adr', 'ADR'), value: deltas.adr, now: current.adr },
    { id: 'kast', label: t('dash_kast', 'KAST'), value: deltas.kast, now: current.kast },
    { id: 'win_rate', label: t('dash_win_rate', 'Win rate'), value: deltas.win_rate, now: current.win_rate },
  ]
    .filter(
      (item): item is typeof item & { value: number; now: number } =>
        typeof item.value === 'number' &&
        Number.isFinite(item.value) &&
        typeof item.now === 'number' &&
        Number.isFinite(item.now) &&
        Math.abs(item.now - item.value) > 1e-9,
    )
    .map((item) => ({ ...item, relative: Math.abs(item.value / (item.now - item.value)) }))
  if (!candidates.length) return t('dash_reading_empty', 'Not enough previous-period data to explain a change yet.')
  const strongest = [...candidates].sort((a, b) => b.relative - a.relative)[0]
  const direction =
    strongest.value > 0 ? t('dash_improved', 'improved') : strongest.value < 0 ? t('dash_dipped', 'dipped') : t('dash_steady', 'stayed level')
  const places = strongest.id === 'rating' || strongest.id === 'kd' ? 2 : 0
  const amount = `${strongest.value > 0 ? '+' : ''}${strongest.value.toFixed(places)}`
  const relative = `${(strongest.relative * 100).toFixed(0)}%`
  return t(
    'dash_reading_body',
    '{metric} {direction} most against the previous period: {amount} ({relative} relative change). Check the training notes below for likely causes.',
  )
    .replace('{metric}', strongest.label)
    .replace('{direction}', direction)
    .replace('{amount}', amount)
    .replace('{relative}', relative)
}

function insightPath(chart?: [string | null, string | null], params?: URLSearchParams): string | null {
  if (!chart?.[0]) return null
  const tab = chart[0] === 'shooting' ? 'aim' : chart[0]
  if (!['aim', 'duels', 'utility', 'impact', 'maps', 'progress'].includes(tab)) return null
  const search = params?.toString()
  return `/${tab}${search ? `?${search}` : ''}`
}

function Score({ label, value }: { label: string; value: number | null | undefined }) {
  const known = value != null && Number.isFinite(value)
  const score = known ? Math.max(0, Math.min(100, value)) : 0
  const tone = known && score >= 90 ? 'var(--gold)' : known && score >= 60 ? 'var(--positive)' : 'var(--text-primary)'
  return (
    <article className="score-card">
      <span>{label}</span>
      <div className="score-ring" style={{ '--score': score, '--score-color': tone } as React.CSSProperties}>
        <strong style={{ color: tone }}>{known ? Math.round(score) : '—'}</strong>
      </div>
    </article>
  )
}
