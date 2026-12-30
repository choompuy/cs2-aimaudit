export type ProgressTone = 'accent' | 'secondary' | 'positive' | 'negative' | 'normal' | 'info' | 'warning' | 'opponent' | 'muted' | 'gold'

export function ProgressBar({
  value,
  tone = 'accent',
  label,
  className,
  animated = false,
}: {
  value: number
  tone?: ProgressTone
  label?: string
  className?: string
  animated?: boolean
}) {
  const percent = Number.isFinite(value) ? Math.max(0, Math.min(100, value)) : 0
  return (
    <span
      className={`progress-bar progress-bar--${tone}${animated ? ' progress-bar--animated' : ''}${className ? ` ${className}` : ''}`}
      role={label ? 'progressbar' : undefined}
      aria-label={label}
      aria-valuemin={label ? 0 : undefined}
      aria-valuemax={label ? 100 : undefined}
      aria-valuenow={label ? percent : undefined}
      aria-hidden={label ? undefined : true}
    >
      <i className="progress-bar-fill" style={{ width: `${percent}%` }} />
    </span>
  )
}
