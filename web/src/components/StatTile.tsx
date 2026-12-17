import type { ReactNode } from 'react'
import { gradeColor, gradeMetric, type GradeThresholds } from '../lib/grading'

export function StatTile({
  label,
  value,
  numericValue,
  thresholds,
  lowerIsBetter = false,
  delta,
  deltaFormatter,
  deltaLabel,
  sampleLabel,
  labels,
  sparkline,
  className = '',
  children,
}: {
  label: string
  value: string
  numericValue: number | null | undefined
  thresholds: GradeThresholds
  lowerIsBetter?: boolean
  delta?: number | null
  deltaFormatter?: (value: number) => string
  deltaLabel?: string
  sampleLabel?: string
  labels: { excellent: string; good: string; normal: string; poor: string }
  sparkline?: ReactNode
  className?: string
  children?: ReactNode
}) {
  const level = gradeMetric(numericValue, thresholds)
  const color = gradeColor(level)
  const deltaText =
    delta == null || !Number.isFinite(delta) ? null : deltaFormatter ? deltaFormatter(delta) : `${delta > 0 ? '+' : ''}${delta.toFixed(2)}`
  const deltaImproved = delta != null && Number.isFinite(delta) && delta > 0 !== Boolean(lowerIsBetter)
  return (
    <article className={`stat-tile-card${className ? ` ${className}` : ''}`}>
      <header className="stat-tile-head">
        <span>{label}</span>
        {sparkline}
      </header>
      <div className="stat-tile-reading">
        <strong style={color ? { color } : undefined}>{value}</strong>
        {level && <span className={`stat-grade stat-grade-${level}`}>{labels[level]}</span>}
      </div>
      {children && <div className="stat-tile-extra">{children}</div>}
      <footer className="stat-tile-foot">
        <span>
          {deltaText && <b className={deltaImproved ? 'delta-up' : delta !== 0 ? 'delta-down' : ''}>{deltaText}</b>} {deltaLabel}
        </span>
        {sampleLabel && <small>{sampleLabel}</small>}
      </footer>
    </article>
  )
}
