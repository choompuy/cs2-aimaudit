import type { ReactNode } from 'react'
import { Link } from 'react-router-dom'
import { gradeMetric } from '../lib/grading'
import type { Grade } from '../lib/stats'
import { ProgressBar, type ProgressTone } from './ProgressBar'

/** Small CSS-drawn blocks for the analysis pages: panels, meters, stat tiles,
 *  column bars and the W/L form strip. No chart library: they are static,
 *  readable at a glance and cheap to render. */

export type Tone = Exclude<ProgressTone, 'secondary' | 'gold'> | null

/** A tone from the shared grading rule; normal values remain uncoloured. */
export function tier(value: number | null | undefined, good: number, bad: number, lowerIsBetter = false): Tone {
  const level = gradeMetric(value, { good, bad, lowerIsBetter })
  return level === 'good' || level === 'excellent' ? 'positive' : level === 'poor' ? 'negative' : null
}

export function Panel({
  title,
  aside,
  actions,
  children,
  className,
}: {
  title: ReactNode
  /** a short note beside the title */
  aside?: ReactNode
  /** controls or links beside the title */
  actions?: ReactNode
  children: ReactNode
  className?: string
}) {
  return (
    <section className={`panel${className ? ` ${className}` : ''}`}>
      <header className="panel-head">
        <h3>{title}</h3>
        {aside != null && <span>{aside}</span>}
        {actions != null && <div className="panel-actions">{actions}</div>}
      </header>
      {children}
    </section>
  )
}

export interface MeterItem {
  key: string
  label: ReactNode
  value: number | null
  text: string
  sub?: string
  tone?: Tone
  max?: number
}

/** Labelled horizontal bars: one measure per row, the value on the right. */
export function Meters({ items, max, empty }: { items: MeterItem[]; max?: number; empty: string }) {
  if (!items.length) return <div className="panel-empty">{empty}</div>
  const top = max ?? Math.max(1e-9, ...items.map((i) => i.value ?? 0))
  return (
    <ul className="meters">
      {items.map((item) => {
        const width = item.value == null ? 0 : Math.max(0, Math.min(1, item.value / (item.max ?? top))) * 100
        return (
          <li key={item.key} className={item.tone ? `tone-${item.tone}` : undefined}>
            <div className="meter-line">
              <span className="meter-label">{item.label}</span>
              <span className="meter-value">
                {item.text}
                {item.sub && <small>{item.sub}</small>}
              </span>
            </div>
            <ProgressBar value={width} tone={item.tone ?? 'secondary'} />
          </li>
        )
      })}
    </ul>
  )
}

export interface StatItem {
  key: string
  label: ReactNode
  value: string
  sub?: ReactNode
  tone?: Tone
}

export function StatTiles({ items, columns }: { items: StatItem[]; columns?: number }) {
  return (
    <div className="stat-tiles" style={columns ? { gridTemplateColumns: `repeat(${columns}, minmax(0, 1fr))` } : undefined}>
      {items.map((item) => (
        <div key={item.key} className={`stat-tile${item.tone ? ` tone-${item.tone}` : ''}`}>
          <span>{item.label}</span>
          <strong>{item.value}</strong>
          {item.sub != null && <small>{item.sub}</small>}
        </div>
      ))}
    </div>
  )
}

interface ColumnItem {
  key: string
  label: string
  value: number | null
  text: string
  title?: string
  tone?: Tone
  grade?: Grade
  muted?: boolean
}

/** Vertical bars with a label under each (bullet number, multikills, ...). */
export function Columns({ items, height = 132, empty }: { items: ColumnItem[]; height?: number; empty: string }) {
  if (!items.length) return <div className="panel-empty">{empty}</div>
  const top = Math.max(1e-9, ...items.map((i) => i.value ?? 0))
  return (
    <div className="columns" style={{ height }}>
      {items.map((item) => (
        <div
          key={item.key}
          className={`column${item.tone ? ` tone-${item.tone}` : ''}${item.grade ? ` grade-${item.grade}` : ''}${item.muted ? ' muted' : ''}`}
          title={item.title}
        >
          <span className="column-value">{item.text}</span>
          <div className="column-bar">
            <i style={{ height: `${(((item.value ?? 0) / top) * 100).toFixed(1)}%` }} />
          </div>
          <span className="column-label">{item.label}</span>
        </div>
      ))}
    </div>
  )
}

/** Kills above the axis, deaths below it, per time bin. */
export function Mirror({ up, down, labels, upName, downName }: { up: number[]; down: number[]; labels: string[]; upName: string; downName: string }) {
  const top = Math.max(1, ...up, ...down)
  return (
    <div className="mirror">
      <div className="mirror-plot">
        {labels.map((label, i) => (
          <div key={label} className="mirror-col" title={`${label}: ${upName} ${up[i] ?? 0} · ${downName} ${down[i] ?? 0}`}>
            <div className="mirror-up">
              <i style={{ height: `${((up[i] ?? 0) / top) * 100}%` }} />
            </div>
            <div className="mirror-down">
              <i style={{ height: `${((down[i] ?? 0) / top) * 100}%` }} />
            </div>
          </div>
        ))}
      </div>
      <div className="mirror-axis">
        <span>{labels[0]}</span>
        <span>{labels[Math.floor(labels.length / 2)]}</span>
        <span>{labels[labels.length - 1]}</span>
      </div>
      <div className="mirror-legend">
        <span className="tone-positive">
          <i />
          {upName}
        </span>
        <span className="tone-negative">
          <i />
          {downName}
        </span>
      </div>
    </div>
  )
}

interface FormGame {
  key: string
  result: string | null
  title: string
  href?: string
}

/** The last results as W / L / D squares, newest on the right. */
export function FormStrip({ games, labels }: { games: FormGame[]; labels: Record<string, string> }) {
  return (
    <ol className="form-strip">
      {games.map((game) => {
        const cls = game.result === 'win' ? 'win' : game.result === 'loss' ? 'loss' : 'tie'
        const body = labels[cls] ?? '?'
        return (
          <li key={game.key} className={cls} title={game.title}>
            {game.href ? <Link to={game.href}>{body}</Link> : body}
          </li>
        )
      })}
    </ol>
  )
}
