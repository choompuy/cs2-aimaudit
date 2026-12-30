import { gradeColor, gradeMetric, type GradeThresholds } from '../lib/grading'
import { ProgressBar, type ProgressTone } from './ProgressBar'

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
  const range = (thresholds.excellent ?? thresholds.good) - thresholds.bad
  const fill = value == null || !Number.isFinite(value) ? 0 : range === 0 ? 0 : Math.max(0, Math.min(100, ((value - thresholds.bad) / range) * 100))
  const tone: ProgressTone = level === 'excellent' ? 'gold' : level === 'good' ? 'positive' : level === 'poor' ? 'negative' : 'normal'
  return (
    <span className={`rating-badge${className ? ` ${className}` : ''}`} aria-label={`${text}${level ? `, ${labels[level]}` : ''}`}>
      <strong style={color ? { color } : undefined}>{text}</strong>
      {showTrack && <ProgressBar value={fill} tone={tone} className="rating-badge-track" />}
      {level && <small>{labels[level]}</small>}
    </span>
  )
}
