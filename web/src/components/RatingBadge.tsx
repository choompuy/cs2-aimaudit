import { gradeColor, gradeMetric, type GradeThresholds } from '../lib/grading'

export function RatingBadge({
  value,
  thresholds,
  labels,
  className = '',
  showTrack = true,
}: {
  value: number | null | undefined
  thresholds: GradeThresholds
  labels: { excellent: string; good: string; normal: string; poor: string }
  className?: string
  showTrack?: boolean
}) {
  const level = gradeMetric(value, thresholds)
  const text = value == null || !Number.isFinite(value) ? '—' : value.toFixed(2)
  const color = gradeColor(level)
  const fill =
    value == null || !Number.isFinite(value)
      ? 0
      : Math.max(0, Math.min(100, ((value - thresholds.bad) / Math.max(1e-9, (thresholds.excellent ?? thresholds.good) - thresholds.bad)) * 100))
  return (
    <span className={`rating-badge${className ? ` ${className}` : ''}`} aria-label={`${text}${level ? `, ${labels[level]}` : ''}`}>
      <strong style={color ? { color } : undefined}>{text}</strong>
      {showTrack && (
        <i className="rating-badge-track" aria-hidden="true">
          <i className="rating-badge-fill" style={{ width: `${fill}%`, ...(color ? { background: color } : {}) }} />
        </i>
      )}
      {level && <small>{labels[level]}</small>}
    </span>
  )
}
