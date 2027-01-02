import { Link } from 'react-router-dom'
import { prettyMap } from '../lib/cells'
import { fmtRatio } from '../lib/fmt'
import { useTranslations } from '../lib/i18n'

export interface FieldMatch {
  id: string
  map: string
  date: string
  result: string
  rating: number | null
}

const STEPS = [0.7, 0.9, 1.1, 1.3]
const step = (rating: number | null) => (rating == null ? 'none' : `s${STEPS.filter((s) => rating >= s).length}`)

/** Every match is a square: wins above the line, losses below, shaded by rating. */
export function MatchField({ matches }: { matches: FieldMatch[] }) {
  const { t } = useTranslations()
  const sorted = [...matches].sort((a, b) => a.date.localeCompare(b.date))
  // one column per day; a long history is folded into months
  const days = new Set(sorted.map((m) => m.date.slice(0, 10))).size
  const length = days > 60 ? 7 : 10
  const columns = new Map<string, FieldMatch[]>()
  for (const match of sorted) {
    const key = match.date.slice(0, length)
    columns.set(key, [...(columns.get(key) ?? []), match])
  }
  if (!columns.size) return null
  const count = (result: string) => sorted.filter((m) => m.result === result).length
  const tallest = (result: string) => Math.max(1, ...[...columns.values()].map((c) => c.filter((m) => m.result === result).length))
  const square = (m: FieldMatch) => {
    const text = `${prettyMap(m.map)} · ${m.date.slice(0, 10)} · ${t('col_rating', 'Rating')} ${m.rating == null ? '—' : fmtRatio(m.rating, 2)}`
    return (
      <Link
        key={m.id}
        className={`field-square ${step(m.rating)}`}
        to={`/match/${encodeURIComponent(m.id)}/overview`}
        title={text}
        aria-label={text}
      />
    )
  }
  const half = (items: FieldMatch[], result: 'win' | 'loss') => (
    <div className={`field-half field-half--${result}`} style={{ minHeight: `${tallest(result) * 14}px` }}>
      {items.filter((m) => m.result === result).map(square)}
    </div>
  )

  return (
    <section className="match-field">
      <header>
        <h2>{t('field_title', 'Wins and losses')}</h2>
        <strong>
          {count('win')}
          <small>{t('form_w', 'W')}</small> {count('loss')}
          <small>{t('form_l', 'L')}</small>
        </strong>
      </header>
      <p className="field-legend">
        {t('field_hint', 'Each square is a match: wins above the line, losses below, ties on it. Shade shows your rating.')}
        <span>
          0.7
          {['s0', 's1', 's2', 's3', 's4'].map((s) => (
            <i key={s} className={`field-square ${s}`} />
          ))}
          1.3
        </span>
      </p>
      <div className="field-scroll">
        {[...columns.entries()].map(([key, items]) => (
          <div className="field-column" key={key}>
            {half(items, 'win')}
            <div className="field-zero">{items.filter((m) => m.result !== 'win' && m.result !== 'loss').map(square)}</div>
            {half(items, 'loss')}
            <small>{key.slice(5)}</small>
          </div>
        ))}
      </div>
    </section>
  )
}
