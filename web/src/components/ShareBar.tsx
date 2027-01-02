import type { CSSProperties } from 'react'
import { finite } from '../lib/cells'
import { fmtPct } from '../lib/fmt'
import { useTranslations } from '../lib/i18n'

export interface ShareSegment {
  key: string
  label: string
  /** colour of the segment: one of the three the styles know */
  tone: 'me' | 'opp' | 'simultaneous'
  n: unknown
  wins: unknown
  wr: unknown
}

const pctText = (value: number | null) => (value == null ? '—' : fmtPct(value, 0))

/** Duel share per segment, with the win rate filled inside each one. */
export function ShareBar({ segments, ariaTemplate }: { segments: ShareSegment[]; ariaTemplate?: string }) {
  const { t } = useTranslations()
  const total = segments.reduce((sum, segment) => sum + (finite(segment.n) ?? 0), 0)
  if (!total) return <div className="panel-empty">{t('no_data', 'No data for the selected filters.')}</div>

  return (
    <div className="share-bar">
      {segments.map(({ key, label, tone, ...row }) => {
        const n = finite(row.n) ?? 0
        if (!n) return null
        const wins = finite(row.wins)
        const wr = finite(row.wr)
        const share = (n / total) * 100
        const fill = wr == null ? 0 : Math.max(0, Math.min(100, wr))
        const wrText = pctText(wr)
        const shareText = fmtPct(share, 0)
        const ariaLabel = (ariaTemplate ?? t('share_bar_aria', '{label}: {share} of duels, win rate {wr}'))
          .replace('{label}', label)
          .replace('{share}', shareText)
          .replace('{wr}', wrText)
        return (
          <div className={`share-bar-item share-bar-item--${tone}`} key={key} style={{ '--share-grow': share } as CSSProperties}>
            <div className={`share-bar-segment share-bar-segment--${tone}`} role="img" aria-label={ariaLabel} tabIndex={0}>
              <i className="share-bar-fill" style={{ width: `${fill}%` }} aria-hidden="true" />
              <div className="share-bar-text" aria-hidden="true">
                <span className="share-bar-text-inner">
                  <span>{label}</span>
                  <span className="share-bar-text-wr">
                    <strong>{wrText}</strong>
                    <small>/ {wins ?? '—'}</small>
                  </span>
                </span>
              </div>
            </div>
            <div className="share-bar-meta">
              <strong>{shareText}</strong>
              <small>/ {n}</small>
            </div>
            <span className="share-bar-tip" aria-hidden="true">
              {ariaLabel}
            </span>
          </div>
        )
      })}
    </div>
  )
}
