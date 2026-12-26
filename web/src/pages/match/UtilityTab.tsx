import { TeamCompare } from './TeamCompare'
import { COMPARED_UTILITY } from './teamTotals'
import { type Translate } from '../../lib/i18n'
import { type TeamPart, type MatchBundle } from './model'
import { TeamTables } from './TeamTables'

const NADES = ['flash', 'smoke', 'he', 'molotov', 'decoy']

export function Utility({ data, t }: { data: MatchBundle['tabs']['utility']; t: Translate }) {
  if (!data.known) return <div className="state-panel">{t('ut_unknown', 'Utility data is not available in this demo parse.')}</div>
  if (!data.table) return <div className="state-panel">{t('ut_none', 'No utility thrown.')}</div>
  const kinds = (part: TeamPart | null) =>
    part?.kinds ?? Object.fromEntries(NADES.map((k) => [k, (data.table?.parts ?? []).reduce((sum, p) => sum + (p.kinds?.[k] ?? 0), 0)]))
  const head = (part: TeamPart | null) => {
    const counts = kinds(part)
    const items = NADES.filter((k) => counts[k])
    return (
      <div className="team-head">
        <h3>{part?.name ?? t('ov_mode_players', 'All players')}</h3>
        {items.length > 0 && (
          <div className="nade-chips">
            {items.map((k) => (
              <span key={k} className={`nade-chip ${k}`}>
                {t(`ut_kind_${k}`, k)}
                <b>{counts[k]}</b>
              </span>
            ))}
          </div>
        )}
      </div>
    )
  }
  return (
    <>
      <TeamCompare table={data.table} columns={COMPARED_UTILITY} t={t} />
      <TeamTables table={data.table} t={t} head={head} settingsKey="match-utility" />
    </>
  )
}
