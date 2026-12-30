import { Help } from './Help'
import type { CSSProperties, ReactNode } from 'react'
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
  help,
}: {
  title: ReactNode
  /** a short note beside the title */
  aside?: ReactNode
  /** controls or links beside the title */
  actions?: ReactNode
  children: ReactNode
  className?: string
  /** what the block shows, behind a "?" beside the title */
  help?: string
}) {
  return (
    <section className={`panel${className ? ` ${className}` : ''}`}>
      <header className="panel-head">
        <h3>
          {title}
          {help && <Help text={help} />}
        </h3>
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
export function Meters({ items, max, empty, className }: { items: MeterItem[]; max?: number; empty: string; className?: string }) {
  if (!items.length) return <div className="panel-empty">{empty}</div>
  const top = max ?? Math.max(1e-9, ...items.map((i) => i.value ?? 0))
  return (
    <ul className={className ? `meters ${className}` : 'meters'}>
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
  help?: string
  /** how the value compares with its benchmark */
  verdict?: { grade: Grade | string; text: string } | null
}

export function StatTiles({ items, columns }: { items: StatItem[]; columns?: number }) {
  return (
    <div className="stat-tiles" style={columns ? { gridTemplateColumns: `repeat(${columns}, minmax(0, 1fr))` } : undefined}>
      {items.map((item) => (
        <div key={item.key} className={`stat-tile${item.tone ? ` tone-${item.tone}` : ''}`}>
          <span>
            {item.label}
            {item.help && <Help text={item.help} />}
          </span>
          <strong>{item.value}</strong>
          {item.verdict && <em className={`verdict grade-${item.verdict.grade}`}>{item.verdict.text}</em>}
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
  /** the sample behind the value, under the label */
  sub?: string
}

/** Vertical bars with a label under each (bullet number, multikills, ...). */
export function Columns({ items, height = 132, max, empty }: { items: ColumnItem[]; height?: number; max?: number; empty: string }) {
  if (!items.length) return <div className="panel-empty">{empty}</div>
  const top = max ?? Math.max(1e-9, ...items.map((i) => i.value ?? 0))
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
          <span className="column-label">
            <span className="column-label-text">{item.label}</span>
            {item.sub != null && <small>{item.sub}</small>}
          </span>
        </div>
      ))}
    </div>
  )
}

/** Parts of one whole: a single stacked bar with the numbers listed under it. */
export function Split({ items, empty }: { items: { key: string; label: string; value: number | null; color?: string }[]; empty: string }) {
  const parts = items.filter((i) => (i.value ?? 0) > 0)
  const total = parts.reduce((sum, i) => sum + (i.value ?? 0), 0)
  if (!total) return <div className="panel-empty">{empty}</div>
  const share = (value: number | null) => ((value ?? 0) / total) * 100
  const partStyle = (item: (typeof parts)[number]) => (item.color ? ({ '--part': item.color } as CSSProperties) : undefined)
  return (
    <div className="split">
      <div className="split-bar" aria-hidden="true">
        {parts.map((i) => (
          <i key={i.key} style={{ flexGrow: i.value ?? 0, ...partStyle(i) }} title={`${i.label}: ${share(i.value).toFixed(0)}%`} />
        ))}
      </div>
      <ul>
        {parts.map((i) => (
          <li key={i.key} style={partStyle(i)}>
            <span>{i.label}</span>
            <b>{share(i.value).toFixed(0)}%</b>
            <small>{i.value}</small>
          </li>
        ))}
      </ul>
    </div>
  )
}

/** A share of 100% as a ring with the number inside. */
export function Ring({ value, label, caption }: { value: number | null | undefined; label: ReactNode; caption?: ReactNode }) {
  const known = typeof value === 'number' && Number.isFinite(value)
  const share = known ? Math.max(0, Math.min(100, value)) : 0
  const text = known ? `${Math.round(value)}%` : '—'
  return (
    <figure>
      <svg viewBox="0 0 36 36" role="img" aria-label={typeof label === 'string' ? `${label}: ${text}` : text}>
        <circle cx="18" cy="18" r="15.5" pathLength="100" />
        <circle cx="18" cy="18" r="15.5" pathLength="100" className="ring-value" strokeDasharray={`${share} 100`} />
        <text x="18" y="18" dominantBaseline="central">
          {text}
        </text>
      </svg>
      <figcaption>
        {label}
        {caption}
      </figcaption>
    </figure>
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
        <span className="mirror-peak">max {top}</span>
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
