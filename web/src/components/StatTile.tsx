import { Help } from './Help'
import type { ReactNode } from 'react'

export type StatGrade = 'excellent' | 'good' | 'normal' | 'poor'

/** A headline number with its change, its history and its place on a benchmark scale. */
export function StatTile({
  label,
  value,
  sparkline,
  change,
  scale,
  help,
}: {
  label: string
  value: string
  help?: string
  sparkline?: ReactNode
  change?: { text: ReactNode; tone: 'up' | 'down' | ''; title: string } | null
  /** position 0-100 on four equal zones, worst to best */
  scale?: { position: number; grade: StatGrade; verdict: string } | null
}) {
  return (
    <article className="stat">
      <header>
        <span>
          {label}
          {help && <Help text={help} />}
        </span>
        {sparkline}
      </header>
      <p>
        <strong>{value}</strong>
        {change && (
          <small className={change.tone} title={change.title}>
            {change.text}
          </small>
        )}
      </p>
      {scale && (
        <footer>
          <span className="stat-scale" aria-hidden="true">
            <i style={{ left: `${scale.position}%` }} className={`grade-${scale.grade}`} />
          </span>
          <span className={`grade-${scale.grade}`}>{scale.verdict}</span>
        </footer>
      )}
    </article>
  )
}
