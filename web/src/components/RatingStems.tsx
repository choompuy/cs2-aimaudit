import { Link } from 'react-router-dom'
import { prettyMap } from '../lib/cells'
import { fmtRatio } from '../lib/fmt'

export interface Stem {
  id: string
  map: string
  date: string
  rating: number
}

/** One thin stem per match, oldest first, with the best and worst flagged. */
export function RatingStems({ stems, empty }: { stems: Stem[]; empty: string }) {
  if (!stems.length) return <div className="panel-empty">{empty}</div>
  const sorted = [...stems].sort((a, b) => a.date.localeCompare(b.date))
  const top = Math.max(1.5, ...sorted.map((s) => s.rating))
  const best = sorted.reduce((a, b) => (b.rating > a.rating ? b : a))
  const worst = sorted.reduce((a, b) => (b.rating < a.rating ? b : a))
  return (
    <div className="stems">
      <i className="stems-par" style={{ bottom: `${(1 / top) * 100}%` }} aria-hidden="true">
        1.00
      </i>
      {sorted.map((stem, i) => {
        const text = `${prettyMap(stem.map)} · ${stem.date.slice(0, 10)} · ${fmtRatio(stem.rating, 2)}`
        const flag = stem === best ? 'best' : stem === worst ? 'worst' : null
        return (
          <Link
            key={`${stem.id}-${i}`}
            className={`stem${flag ? ` stem--${flag}` : ''}`}
            to={`/match/${encodeURIComponent(stem.id)}/overview`}
            title={text}
            aria-label={text}
          >
            <i style={{ height: `${(stem.rating / top) * 100}%` }}>{flag && <b>{fmtRatio(stem.rating, 2)}</b>}</i>
          </Link>
        )
      })}
    </div>
  )
}
