import type { CSSProperties } from 'react'
import { enumLabel, finite } from '../lib/cells'
import { fmtPct } from '../lib/fmt'
import { useTranslations } from '../lib/i18n'

type Row = Record<string, unknown>

const ORDER = ['me', 'opp', 'simultaneous'] as const

const pctText = (value: number | null) => (value == null ? '—' : fmtPct(value, 0))

/** Who fired first: duel share per case, with the win rate filled inside each segment. */
export function ShareBar({ rows }: { rows: Row[] }) {
  const { t } = useTranslations()
  const byCase = new Map(rows.map((row) => [String(row.case), row]))
  const counts = new Map(ORDER.map((key) => [key, finite(byCase.get(key)?.n) ?? 0]))
  const total = [...counts.values()].reduce((sum, n) => sum + n, 0)
  if (!total) return <div className="panel-empty">{t('no_data', 'No data for the selected filters.')}</div>

  return (
    <div className="share-bar">
      {ORDER.map((key) => {
        const n = counts.get(key) ?? 0
        if (!n) return null
        const row = byCase.get(key) ?? {}
        const wins = finite(row.wins)
        const wr = finite(row.wr)
        const share = (n / total) * 100
        const fill = wr == null ? 0 : Math.max(0, Math.min(100, wr))
        const label = enumLabel('case', key, t)
        const wrText = pctText(wr)
        const shareText = fmtPct(share, 0)
        const ariaLabel = t('share_bar_aria', '{label}: {share} of duels, win rate {wr}')
          .replace('{label}', label)
          .replace('{share}', shareText)
          .replace('{wr}', wrText)
        return (
          <div className={`share-bar-item share-bar-item--${key}`} key={key} style={{ '--share-grow': share } as CSSProperties}>
            <div className={`share-bar-segment share-bar-segment--${key}`} role="img" aria-label={ariaLabel} tabIndex={0}>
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
