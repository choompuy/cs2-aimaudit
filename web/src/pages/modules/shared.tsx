import { Help } from '../../components/Help'
import { useNavigate } from 'react-router-dom'
import { finite, fmtMetric, metricLabel, prettyMap } from '../../lib/cells'
import { fmtPct } from '../../lib/fmt'
import { useTranslations, type Translate } from '../../lib/i18n'
import type { SparkPoint } from '../../components/Sparkline'
import { MetricTrendCard } from '../../components/MetricTrendCard'
import { Meters, type MeterItem } from '../../components/viz'
import { lazy, Suspense } from 'react'

const TrendChart = lazy(() => import('../../components/charts').then((m) => ({ default: m.TrendChart })))

export type DataRow = Record<string, unknown>

export function TrendSection({
  trends,
  metrics,
  values,
  className = 'trend-grid',
  descriptions,
  deltas,
  sparkline = false,
}: {
  trends: Record<string, DataRow[]>
  metrics: string[]
  values?: unknown
  className?: string
  descriptions?: Record<string, string>
  deltas?: DataRow
  sparkline?: boolean
}) {
  return (
    <section className={className}>
      {metrics.map((metric, index) => (
        <TrendCard
          key={metric}
          metric={metric}
          total={num(obj(values)[metric])}
          rows={trends[metric] ?? []}
          description={descriptions?.[metric]}
          delta={num(deltas?.[metric])}
          sparkline={sparkline}
          colorIndex={index + 1}
        />
      ))}
    </section>
  )
}

function TrendCard({
  metric,
  total,
  rows: points0,
  description,
  delta,
  sparkline = false,
  colorIndex = 1,
}: {
  metric: string
  total?: number | null
  rows: DataRow[]
  description?: string
  delta?: number | null
  sparkline?: boolean
  colorIndex?: number
}) {
  const { t, language } = useTranslations()
  const navigate = useNavigate()
  const points = points0.map((row) => {
    const result = row.result === 'win' ? t('form_w', 'W') : row.result === 'loss' ? t('form_l', 'L') : row.result === 'tie' ? t('form_d', 'D') : ''
    const score = Array.isArray(row.score) ? row.score.join(':') : ''
    const label = [typeof row.date === 'string' ? row.date.slice(0, 10) : '', prettyMap(row.map), result, score].filter(Boolean).join(' · ')
    return {
      value: finite(row.value),
      roll: finite(row.roll),
      label: label || `#${row.i ?? ''}`,
      result: typeof row.result === 'string' ? row.result : undefined,
      demoId: typeof row.demo_id === 'string' ? row.demo_id : undefined,
    }
  })
  const headline = total ?? points.findLast((p) => p.value != null)?.value
  const format = (v: number) => fmtMetric(metric, v)
  const openMatch = (demoId: string) => navigate(`/match/${encodeURIComponent(demoId)}/overview`)
  const sparkPoints: SparkPoint[] = points0.map((row) => ({
    value: finite(row.value),
    demo_id: typeof row.demo_id === 'string' ? row.demo_id : '',
    map: prettyMap(row.map),
    date: typeof row.date === 'string' ? row.date.slice(0, 10) : '',
    result: typeof row.result === 'string' ? row.result : '',
    score: Array.isArray(row.score) && row.score.length === 2 ? ([Number(row.score[0]), Number(row.score[1])] as [number, number]) : null,
  }))
  if (sparkline)
    return (
      <MetricTrendCard
        className="aim-trend-card"
        label={metricLabel(metric, t)}
        value={headline == null ? '—' : format(headline)}
        delta={delta}
        lowerIsBetter={metric === 'aim_err'}
        points={sparkPoints}
        formatValue={(value) => (value == null ? '—' : format(value))}
        resultLabel={(result) => t(`result_${result}`, result)}
        locale={language}
        openChartLabel={t('metric_chart_expand', 'Expand graph')}
        openMatchLabel={t('dash_open_match', 'Open match')}
        closeLabel={t('metric_chart_close', 'Close chart')}
        helpText={t('metric_chart_help', 'Each point is one match. Select a match to inspect its details, then open it.')}
        detailText={description}
        historyLabel={t('metric_chart_history', 'Match history')}
        matchesLabel={t('module_matches', 'matches')}
        colorIndex={colorIndex}
      />
    )
  return (
    <article className="trend-card">
      <div>
        <span>{metricLabel(metric, t)}</span>
        <strong>{headline == null ? '—' : format(headline)}</strong>
      </div>
      {points.filter((p) => p.value != null).length > 1 ? (
        <Suspense fallback={<div className="trend-empty" />}>
          <TrendChart
            points={points}
            reference={metric === 'rating' ? 1 : undefined}
            format={format}
            valueName={t('trend_value', 'Match')}
            rollName={t('trend_roll', '5-match mean')}
            onPointClick={openMatch}
          />
        </Suspense>
      ) : (
        <div className="trend-empty">{t('dash_no_samples', 'Not enough samples')}</div>
      )}
      <small>
        {points0.length} {t('module_matches', 'matches')}
      </small>
    </article>
  )
}

export function Funnel({ value, t }: { value: unknown; t: Translate }) {
  const f = obj(value)
  const base = num(f.base) ?? 0
  if (!base) return <div className="panel-empty">{t('no_data', 'No data for the selected filters.')}</div>
  const steps: MeterItem[] = [
    { key: 'base', label: t('dc_fn_deaths', 'Deaths'), value: base, text: String(base), sub: '100%', tone: 'muted' },
    {
      key: 'zone',
      label: t('dc_fn_in_zone', 'In trade zone'),
      value: num(f.in_zone),
      text: String(f.in_zone ?? 0),
      sub: fmtPct(((num(f.in_zone) ?? 0) / base) * 100, 0),
      tone: 'normal',
    },
    {
      key: 'avenged',
      label: t('dc_fn_avenged', 'Avenged'),
      value: num(f.avenged),
      text: String(f.avenged ?? 0),
      sub: fmtPct(((num(f.avenged) ?? 0) / base) * 100, 0),
      tone: 'positive',
    },
  ]
  return <Meters className="funnel" items={steps} max={base} empty="" />
}

export function SectionTitle({ title, help }: { title: string; help?: string }) {
  return (
    <div className="section-heading">
      <h2>
        {title}
        {help && <Help text={help} />}
      </h2>
    </div>
  )
}

export function obj(value: unknown): DataRow {
  return value && typeof value === 'object' && !Array.isArray(value) ? (value as DataRow) : {}
}

export function rows(value: unknown): DataRow[] {
  return Array.isArray(value) ? value.filter((row): row is DataRow => Boolean(row) && typeof row === 'object' && !Array.isArray(row)) : []
}

export function num(value: unknown): number | null {
  return finite(value)
}
