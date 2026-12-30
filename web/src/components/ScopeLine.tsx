import { type DashboardBundle } from '../lib/api'
import { type Translate } from '../lib/i18n'

/** What the numbers on the page are counted from: how much was played,
    with the previous window's counts alongside when the period has one. */
export function ScopeLine({ bundle, t }: { bundle: Pick<DashboardBundle, 'counts' | 'scope' | 'counts_previous'>; t: Translate }) {
  const { counts, counts_previous: prev } = bundle
  const item = (value: number, label: string, prevValue?: number) => (
    <span>
      <b>{value}</b> {label}
      {prevValue != null && (
        <small className="scope-prev">{t('scope_prev', 'prev {n}').replace('{n}', String(prevValue))}</small>
      )}
    </span>
  )
  return (
    <div className="module-context">
      {item(counts.matches, t('module_matches', 'matches'), prev?.matches)}
      {item(counts.rounds, t('module_rounds', 'rounds'), prev?.rounds)}
      {item(counts.duels, t('module_duels', 'duels'), prev?.duels)}
    </div>
  )
}
