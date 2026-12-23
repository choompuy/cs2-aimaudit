import { Sparkline } from '../../components/Sparkline'
import { prettyMap } from '../../lib/cells'
import { type Translate } from '../../lib/i18n'
import { gradeOf, isNotable, isNumber, scalePosition } from '../../lib/stats'
import { benchmarkOf, formatMetric, METRICS, type DashboardData, type Metric, type Summary, type TrendRow } from './model'

type Props = { data: DashboardData; summary: Summary; t: Translate; language: string }

/** Every headline number with its change, its history and its place on the benchmark scale. */
export function StatGrid(props: Props) {
  return (
    <section className="stat-grid" aria-label={props.t('dash_summary', 'Performance summary')}>
      {METRICS.map((metric) => (
        <Stat key={metric.id} metric={metric} {...props} />
      ))}
    </section>
  )
}

function Stat({ metric, data, summary, t, language }: Props & { metric: Metric }) {
  const value = summary.cur[metric.id]
  const delta = summary.delta?.[metric.id]
  const benchmark = benchmarkOf(data, metric)
  const label = t(metric.key, metric.fallback)
  const known = isNumber(value)
  const grade = known && benchmark ? gradeOf(value, benchmark) : null
  const better = isNumber(delta) && (metric.best === 'low' ? delta < 0 : delta > 0)
  const notable = isNumber(delta) && isNotable(delta, benchmark)
  const points = ((data.trends as Record<string, TrendRow[]> | undefined)?.[metric.id] ?? [])
    .filter((p) => isNumber(p.value))
    .map((p) => ({ ...p, map: prettyMap(p.map) }))
  const names = { excellent: 'Excellent', good: 'Good', normal: 'Average', poor: 'Needs work' }
  return (
    <article className="stat">
      <header>
        <span>{label}</span>
        <Sparkline
          points={points}
          openChartLabel={t('metric_chart_expand', 'Expand graph')}
          openMatchLabel={t('dash_open_match', 'Open match')}
          metricLabel={label}
          formatValue={(v) => formatMetric(v, metric)}
          resultLabel={(result) => t(`result_${result}`, result)}
          locale={language}
          closeLabel={t('metric_chart_close', 'Close chart')}
          helpText={t('metric_chart_help', 'Each point is one match. Select a match to inspect its details, then open it.')}
          matchesLabel={t('metric_chart_history', 'Match history')}
        />
      </header>
      <p>
        <strong>{formatMetric(value, metric)}</strong>
        {isNumber(delta) && delta !== 0 && (
          <small className={notable ? (better ? 'up' : 'down') : ''} title={t('dash_vs_previous', 'vs previous period')}>
            {delta > 0 ? '▲' : '▼'} {formatMetric(Math.abs(delta), metric)}
          </small>
        )}
      </p>
      {known && benchmark && grade && (
        <footer>
          <span className="stat-scale" aria-hidden="true">
            <i style={{ left: `${scalePosition(value, benchmark)}%` }} className={`grade-${grade}`} />
          </span>
          <span className={`grade-${grade}`}>{t(`grade_${grade}`, names[grade])}</span>
        </footer>
      )}
    </article>
  )
}
