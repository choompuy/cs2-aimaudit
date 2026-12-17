import type { ReactNode } from 'react'
import { Sparkline, type SparkPoint } from './Sparkline'

export function MetricTrendCard({
  label,
  value,
  delta,
  lowerIsBetter = false,
  points,
  formatValue,
  resultLabel,
  locale,
  openChartLabel,
  openMatchLabel,
  closeLabel,
  helpText,
  historyLabel,
  matchesLabel,
  colorIndex,
  detailText,
  className = '',
  children,
}: {
  label: string
  value: string
  delta?: number | null
  lowerIsBetter?: boolean
  points: SparkPoint[]
  formatValue: (value: number | null) => string
  resultLabel: (result: string) => string
  locale: string
  openChartLabel: string
  openMatchLabel: string
  closeLabel: string
  helpText: string
  historyLabel: string
  matchesLabel: string
  colorIndex: number
  detailText?: string
  className?: string
  children?: ReactNode
}) {
  const deltaText = delta == null || !Number.isFinite(delta) ? '' : `${delta > 0 ? '+' : ''}${formatValue(delta)}`
  const deltaClass = delta == null || Math.abs(delta) < 1e-9 ? 'delta-neutral' : delta > 0 !== lowerIsBetter ? 'delta-positive' : 'delta-negative'
  return (
    <article
      className={`metric-card metric-tile metric-trend-card ${className}`}
      style={{ '--spark-color': `var(--chart-${colorIndex})` } as React.CSSProperties}
    >
      <div className="metric-top">
        <span>{label}</span>
        <Sparkline
          points={points}
          openChartLabel={openChartLabel}
          openMatchLabel={openMatchLabel}
          metricLabel={label}
          formatValue={formatValue}
          resultLabel={resultLabel}
          locale={locale}
          closeLabel={closeLabel}
          helpText={helpText}
          detailText={detailText}
          matchesLabel={historyLabel}
        />
      </div>
      <div className="metric-reading">
        <div className="metric-value-group">
          <strong>{value}</strong>
          <div className="metric-subline">
            {deltaText && <span className={deltaClass}>{deltaText}</span>}
            <span className="metric-match-count">
              {points.length} {matchesLabel}
            </span>
          </div>
        </div>
      </div>
      {children}
    </article>
  )
}
