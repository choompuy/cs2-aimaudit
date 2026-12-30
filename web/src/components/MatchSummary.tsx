import type { SparkPoint } from './Sparkline'
import type { ReactNode } from 'react'

export function MatchSummary({
  point,
  metricLabel,
  valueLabel,
  resultLabel,
  locale,
  variant,
  style,
}: {
  point: SparkPoint
  metricLabel: string
  valueLabel: ReactNode
  resultLabel: (result: string) => string
  locale: string
  variant: 'float' | 'chart' | 'timeline'
  style?: React.CSSProperties
}) {
  const date = point.date ? new Date(`${point.date}T00:00:00`).toLocaleDateString(locale, { year: 'numeric', month: 'short', day: 'numeric' }) : ''
  const score = point.score ? `${point.score[0]} : ${point.score[1]}` : ''
  const content = (
    <>
      <div className="match-summary-head">
        <strong>{point.map || 'Unknown map'}</strong>
        {date && <time>{date}</time>}
      </div>
      <div className={`match-summary-result ${point.result}`}>
        <b>{resultLabel(point.result)}</b>
        {score && <span>{score}</span>}
      </div>
      <div className="match-summary-metric">
        <span>{metricLabel}</span>
        <b>{valueLabel}</b>
      </div>
    </>
  )
  return (
    <div className={`match-summary match-summary-${variant}`} style={style}>
      {content}
    </div>
  )
}
