import { gradeColor, gradeMetric, type GradeThresholds } from '../lib/grading'
import { fmtPct, fmtRatio } from '../lib/fmt'
import { prettyMap } from '../lib/cells'
import { RatingBadge } from './RatingBadge'

export function MapCard({
  map,
  matches,
  rating,
  winRate,
  kd,
  adr,
  ctWin,
  tWin,
  ratingThresholds,
  winRateThresholds,
  labels,
  sampleLabel,
  matchesLabel,
}: {
  map: string
  matches: number
  rating: number | null
  winRate: number | null
  kd: number | null
  adr: number | null
  ctWin: number | null
  tWin: number | null
  ratingThresholds: GradeThresholds
  winRateThresholds: GradeThresholds
  labels: { excellent: string; good: string; normal: string; poor: string; rating: string; winRate: string; kd: string; adr: string; sides: string }
  sampleLabel: string
  matchesLabel: string
}) {
  const winColor = gradeColor(gradeMetric(winRate, winRateThresholds))
  const smallSample = matches < 5
  return (
    <article className="map-card">
      <header>
        <strong>{prettyMap(map)}</strong>
        <span>
          {matches} {matchesLabel}
        </span>
      </header>
      <div className="map-card-main">
        <RatingBadge value={rating} thresholds={ratingThresholds} labels={labels} showTrack={false} />
        <small>{labels.rating}</small>
      </div>
      {smallSample && <p className="map-card-sample">{sampleLabel}</p>}
      <dl>
        <div>
          <dt>{labels.winRate}</dt>
          <dd style={winColor ? { color: winColor } : undefined}>{fmtPct(winRate, 0)}</dd>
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
          <dt>{labels.sides}</dt>
          <dd>
            {fmtPct(ctWin, 0)} / {fmtPct(tWin, 0)}
          </dd>
        </div>
      </dl>
    </article>
  )
}
