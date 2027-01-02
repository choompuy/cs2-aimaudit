import { useNavigate, Link } from 'react-router-dom'
import { gradeColor, gradeMetric, type GradeThresholds } from '../lib/grading'
import { fmtPct, fmtRatio } from '../lib/fmt'
import { prettyMap } from '../lib/cells'
import { RatingBadge } from './RatingBadge'
import { RatingBars } from './RatingBars'
import { MapIcon } from './MapIcon'

/** One bar: a share of 100, or two opposing counts when `against` is set. */
export type Visual = { label: string; text: string; value: number | null; against?: number | null }

type MapCardLabels = {
  excellent: string
  good: string
  normal: string
  poor: string
  rating: string
  winRate: string
  kd: string
  adr: string
  kast: string
  win: string
  tie: string
  loss: string
  distribution: string
  distributionHint: string
  vsAverage: string
}

export function MapCard({
  map,
  artwork,
  matches,
  rating,
  winRate,
  kd,
  adr,
  kast,
  record,
  visuals,
  average,
  ratingThresholds,
  winRateThresholds,
  labels,
  matchesLabel,
  ratings,
  to,
}: {
  map: string
  artwork?: { background?: string; icon?: string }
  matches: number
  rating: number | null
  winRate: number | null
  kd: number | null
  adr: number | null
  kast: number | null
  record: [wins: number, ties: number, losses: number]
  visuals: { title: string; rows: Visual[] }[]
  /** the player's own numbers over all maps: what each card is compared with */
  average: { rating: number | null; kd: number | null; adr: number | null; kast: number | null }
  ratingThresholds: GradeThresholds
  winRateThresholds: GradeThresholds
  labels: MapCardLabels
  matchesLabel: string
  ratings: number[]
  /** the per-map page this card opens */
  to?: string
}) {
  const navigate = useNavigate()
  const winGrade = gradeMetric(winRate, winRateThresholds)
  const winColor = gradeColor(winGrade)
  const percent = (value: number | null) => (value == null ? '—' : fmtPct(value, 0))
  const [wins, ties, losses] = record
  const delta = (value: number | null, mean: number | null, digits: number) => {
    if (value == null || mean == null) return null
    const diff = Number((value - mean).toFixed(digits))
    return (
      <small className={diff > 0 ? 'up' : diff < 0 ? 'down' : undefined} title={labels.vsAverage}>
        {diff > 0 ? '▲ +' : diff < 0 ? '▼ ' : '= '}
        {diff.toFixed(digits)}
      </small>
    )
  }

  return (
    <article
      className={`map-card${to ? ' map-card--link' : ''}`}
      onClick={
        to
          ? (event) => {
              if ((event.target as Element).closest('a, button, summary, details, input, select, textarea')) return
              navigate(to)
            }
          : undefined
      }
    >
      <header className={`map-card-hero${artwork?.background ? ' map-card-hero--scene' : ''}`}>
        {artwork?.background && <img src={artwork.background} alt="" loading="lazy" className="map-card-art" />}
        <div className="map-card-hero-content">
          <div className="map-card-identity">
            <MapIcon src={artwork?.icon} />
            <div>
              <h3>{to ? <Link to={to}>{prettyMap(map)}</Link> : prettyMap(map)}</h3>
              <span className="map-card-matches">
                {matches} {matchesLabel}
              </span>
            </div>
          </div>
          <div className="map-card-win-rate">
            <strong style={winColor ? { color: winColor } : undefined}>{percent(winRate)}</strong>
            <span>{labels.winRate}</span>
          </div>
        </div>
        <div className="map-card-record">
          <span className="up">
            {wins} {labels.win}
          </span>
          <span>
            {ties} {labels.tie}
          </span>
          <span className="down">
            {losses} {labels.loss}
          </span>
        </div>
        <div className="map-result-bar" aria-hidden="true">
          {wins > 0 && <i className="up" style={{ flexGrow: wins }} />}
          {ties > 0 && <i style={{ flexGrow: ties }} />}
          {losses > 0 && <i className="down" style={{ flexGrow: losses }} />}
        </div>
      </header>
      <dl className="map-card-metrics">
        <div>
          <dt>{labels.rating}</dt>
          <dd>
            <RatingBadge value={rating} thresholds={ratingThresholds} labels={labels} showTrack={false} />
            {delta(rating, average.rating, 2)}
          </dd>
        </div>
        <div>
          <dt>{labels.kd}</dt>
          <dd>
            {fmtRatio(kd, 2)}
            {delta(kd, average.kd, 2)}
          </dd>
        </div>
        <div>
          <dt>{labels.adr}</dt>
          <dd>
            {fmtRatio(adr, 0)}
            {delta(adr, average.adr, 0)}
          </dd>
        </div>
        <div>
          <dt>{labels.kast}</dt>
          <dd>
            {percent(kast)}
            {delta(kast, average.kast, 0)}
          </dd>
        </div>
      </dl>
      <RatingBars values={ratings} label={labels.distribution} hint={labels.distributionHint} />
      <div className="map-card-groups">
        {visuals.map((group) => (
          <section key={group.title}>
            <h4>{group.title}</h4>
            {group.rows.map((row) => {
              const versus = row.against !== undefined
              const total = versus ? (row.value ?? 0) + (row.against ?? 0) : 100
              const share = total ? ((row.value ?? 0) / total) * 100 : 0
              return (
                <div key={row.label} className="map-visual">
                  <span>{row.label}</span>
                  <b>{row.text}</b>
                  <i className={versus && total ? 'versus' : undefined} aria-hidden="true">
                    <em style={{ width: `${Math.min(100, share)}%` }} />
                  </i>
                </div>
              )
            })}
          </section>
        ))}
      </div>
    </article>
  )
}
