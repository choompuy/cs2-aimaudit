import { fmtRatio } from '../lib/fmt'
import type { Translate } from '../lib/i18n'

type ScorePart = { part: string; value: number; weight: number }

/** Shows the exact normalized inputs and their effective contribution to a composite score. */
export function ScoreBreakdown({
  title,
  score,
  parts,
  t,
  emptyLabel,
}: {
  title: string
  score: number | null
  parts: ScorePart[]
  t: Translate
  emptyLabel: string
}) {
  const valid = parts.filter((part) => Number.isFinite(part.value) && Number.isFinite(part.weight) && part.weight > 0)
  const hasScore = score != null && Number.isFinite(score)
  return (
    <details className="score-breakdown">
      <summary className="score-breakdown-head">
        <div>
          <span className="eyebrow">{t('score_breakdown_label', 'SCORE BREAKDOWN')}</span>
          <h3>{title}</h3>
        </div>
        <strong>
          {hasScore ? fmtRatio(score!, 0) : '—'}
          <small> / 100</small>
        </strong>
      </summary>
      {valid.length ? (
        <div className="score-breakdown-rows">
          {valid.map((part) => {
            const weight = part.weight * 100
            const contribution = part.value * part.weight
            return (
              <div className="score-breakdown-row" key={part.part}>
                <div className="score-breakdown-label">
                  <span>{t(`dc_part_${part.part}`, part.part)}</span>
                  <small>{fmtRatio(part.value, 0)}</small>
                </div>
                <div className="score-breakdown-track" aria-hidden="true">
                  <i style={{ width: `${Math.max(0, Math.min(100, part.value))}%` }} />
                </div>
                <div className="score-breakdown-meta">
                  <span>
                    {t('score_weight', 'Weight')} {weight.toFixed(0)}%
                  </span>
                  <b>
                    {t('score_contribution', 'Contribution')} {contribution.toFixed(1)}
                  </b>
                </div>
              </div>
            )
          })}
        </div>
      ) : (
        <div className="score-breakdown-empty">{emptyLabel}</div>
      )}
    </details>
  )
}
