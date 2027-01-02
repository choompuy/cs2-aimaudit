import { useNavigate, Link } from 'react-router-dom'
import { gradeColor, gradeMetric, type GradeThresholds } from '../lib/grading'
import { fmtPct, fmtRatio } from '../lib/fmt'
import { prettyMap } from '../lib/cells'
import { ProgressBar, type ProgressTone } from './ProgressBar'
import { RatingBadge } from './RatingBadge'
import { MatchDots, type Dot } from './MatchDots'
import { MapIcon } from './MapIcon'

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
  sides: string
  headshots: string
  accuracy: string
  opening: string
  details: string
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
  ctWin,
  tWin,
  headshots,
  accuracy,
  opening,
  ratingThresholds,
  winRateThresholds,
  labels,
  sampleLabel,
  matchesLabel,
  dots,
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
  ctWin: number | null
  tWin: number | null
  headshots: number | null
  accuracy: number | null
  opening: number | null
  ratingThresholds: GradeThresholds
  winRateThresholds: GradeThresholds
  labels: MapCardLabels
  sampleLabel: string
  matchesLabel: string
  dots: Dot[]
  /** the per-map page this card opens */
  to?: string
}) {
  const navigate = useNavigate()
  const winGrade = gradeMetric(winRate, winRateThresholds)
  const winColor = gradeColor(winGrade)
  const winTone: ProgressTone = winGrade === 'excellent' ? 'gold' : winGrade === 'good' ? 'positive' : winGrade === 'poor' ? 'negative' : 'normal'
  const percent = (value: number | null) => (value == null ? '—' : fmtPct(value, 0))
  const extra = [
    { label: labels.headshots, value: headshots },
    { label: labels.accuracy, value: accuracy },
    { label: labels.opening, value: opening },
  ].filter((item) => item.value != null)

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
        <ProgressBar value={winRate ?? 0} tone={winTone} />
      </header>
      <dl className="map-card-metrics">
        <div>
          <dt>{labels.rating}</dt>
          <dd>
            <RatingBadge value={rating} thresholds={ratingThresholds} labels={labels} showTrack={false} />
          </dd>
        </div>
        <div>
          <dt>{labels.kd}</dt>
          <dd>{fmtRatio(kd, 2)}</dd>
        </div>
        <div>
          <dt>{labels.adr}</dt>
          <dd>{fmtRatio(adr, 0)}</dd>
        </div>
        <div>
          <dt>{labels.kast}</dt>
          <dd>{percent(kast)}</dd>
        </div>
      </dl>
      <MatchDots dots={dots} label={labels.rating} />
      {matches < 5 && <p className="map-card-sample">{sampleLabel}</p>}
      <details className="map-card-details">
        <summary>{labels.details}</summary>
        <dl>
          <div>
            <dt>{labels.sides}</dt>
            <dd>
              {percent(ctWin)} / {percent(tWin)}
            </dd>
          </div>
          {extra.map((item) => (
            <div key={item.label}>
              <dt>{item.label}</dt>
              <dd>{percent(item.value)}</dd>
            </div>
          ))}
        </dl>
      </details>
    </article>
  )
}
