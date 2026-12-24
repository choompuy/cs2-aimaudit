import { Link } from 'react-router-dom'
import { median } from '../lib/stats'

export interface Dot {
  id: string
  value: number
  title: string
}

const SCALE = 2
const at = (value: number) => `${(Math.max(0, Math.min(SCALE, value)) / SCALE) * 100}%`

/** Each match as a dot on a shared 0-2 scale, so maps compare by eye; the line is the median. */
export function MatchDots({ dots, label }: { dots: Dot[]; label: string }) {
  const middle = dots.length >= 3 ? median(dots.map((d) => d.value)) : null
  return (
    <div className="match-dots" role="group" aria-label={label}>
      <i className="match-dots-one" style={{ left: at(1) }} aria-hidden="true" />
      {middle != null && <i className="match-dots-median" style={{ left: at(middle) }} title={middle.toFixed(2)} />}
      {dots.map((dot) => (
        <Link
          key={dot.id}
          to={`/match/${encodeURIComponent(dot.id)}/overview`}
          style={{ left: at(dot.value) }}
          title={dot.title}
          aria-label={dot.title}
        />
      ))}
    </div>
  )
}
