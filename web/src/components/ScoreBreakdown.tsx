import { useState } from 'react'
import { fmtRatio } from '../lib/fmt'
import type { Translate } from '../lib/i18n'
import { ProgressBar } from './ProgressBar'

type ScorePart = { part: string; value: number; weight: number }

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
  const [open, setOpen] = useState(false)
  return (
    <details className="score-breakdown" open={open} onToggle={(event) => setOpen(event.currentTarget.open)}>
      <summary className="score-breakdown-head">
        <div className="score-breakdown-heading">
          <svg viewBox="0 0 20 20" aria-hidden="true">
            <path d="M2 5h9M2 10h15M2 15h12" />
          </svg>
          <h2>{title}</h2>
          <span className="score-breakdown-score">
            <strong>{hasScore ? fmtRatio(score, 0) : '—'}</strong>
            <small>/100</small>
          </span>
          <span className="score-breakdown-caret" aria-hidden="true" />
        </div>
        <ProgressBar value={hasScore ? score : 0} tone="secondary" />
      </summary>
      {valid.length ? (
        <div className="score-breakdown-rows">
          {valid.map((part) => {
            const metadata = `${t('score_weight', 'Weight')} ${(part.weight * 100).toFixed(0)}% · ${t('score_contribution', 'Contribution')} ${(
              part.value * part.weight
            ).toFixed(1)}`
            return (
              <div className="score-breakdown-row" key={part.part} title={metadata}>
                <div className="score-breakdown-reading">
                  <span>{t(`dc_part_${part.part}`, part.part)}</span>
                  <strong>{fmtRatio(part.value, 0)}</strong>
                </div>
                <ProgressBar value={part.value} tone="secondary" />
                <span className="score-breakdown-sr-only">{metadata}</span>
              </div>
            )
          })}
        </div>
      ) : (
        <p className="score-breakdown-empty">{emptyLabel}</p>
      )}
    </details>
  )
}
