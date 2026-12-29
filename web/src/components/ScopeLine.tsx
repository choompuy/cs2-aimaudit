import { type DashboardBundle } from '../lib/api'
import { type Translate } from '../lib/i18n'

/** What the numbers on the page are counted from: how much was played. */
export function ScopeLine({ bundle, t }: { bundle: Pick<DashboardBundle, 'counts' | 'scope'>; t: Translate }) {
  const { counts } = bundle
  return (
    <div className="module-context">
      <span>
        <b>{counts.matches}</b> {t('module_matches', 'matches')}
      </span>
      <span>
        <b>{counts.rounds}</b> {t('module_rounds', 'rounds')}
      </span>
      <span>
        <b>{counts.duels}</b> {t('module_duels', 'duels')}
      </span>
    </div>
  )
}
