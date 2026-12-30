import { useTranslations } from '../lib/i18n'
import { useFilterParams } from '../lib/params'
import { Button, Input } from './Controls'
import { CheckList, FilterSelect, WeaponClassList } from './FilterFields'
import { SideFilter } from './SideFilter'

export const MATCH_FILTER_KEYS = ['side', 'round_from', 'round_to', 'weapons', 'classes', 'results']

/** The filters of one match, in the same dropdowns the Dashboard uses. */
export function MatchControls({ rounds, weapons, weaponClasses }: { rounds: number; weapons: string[]; weaponClasses: Record<string, string> }) {
  const { params, commit, set, count } = useFilterParams()
  const { t } = useTranslations()
  // a round range is both ends or none: one end set fills the other with the match edge
  const setRound = (key: 'round_from' | 'round_to', value: string) =>
    commit((next) => {
      if (!value) {
        next.delete('round_from')
        next.delete('round_to')
        return
      }
      next.set(key, value)
      if (!next.has('round_from')) next.set('round_from', '1')
      if (!next.has('round_to')) next.set('round_to', String(rounds))
    })
  const roundField = (key: 'round_from' | 'round_to', label: string) => (
    <label>
      {label}
      <Input type="number" min="1" max={rounds} value={params.get(key) ?? ''} onChange={(event) => setRound(key, event.target.value)} />
    </label>
  )
  return (
    <div className="dashboard-controls match-controls">
      <SideFilter value={params.get('side') ?? 'All'} onChange={(value) => set('side', value)} />
      <FilterSelect label={t('match_rounds_filter', 'Rounds')} count={params.has('round_from') ? 1 : 0}>
        <div className="filter-distance">
          {roundField('round_from', t('match_round_from', 'Round from'))}
          {roundField('round_to', t('match_round_to', 'Round to'))}
        </div>
      </FilterSelect>
      <FilterSelect label={t('flt_weapons', 'Weapon')} count={count(['weapons', 'classes'])}>
        <WeaponClassList weapons={weapons} weaponClasses={weaponClasses} />
      </FilterSelect>
      <FilterSelect label={t('match_result', 'Result')} count={count(['results'])}>
        <CheckList
          name="results"
          options={[
            { value: 'kill', label: t('res_kill', 'Kill') },
            { value: 'death', label: t('res_death', 'Death') },
          ]}
        />
      </FilterSelect>
      {count(MATCH_FILTER_KEYS) > 0 && (
        <Button className="filter-reset" onClick={() => commit((next) => MATCH_FILTER_KEYS.forEach((key) => next.delete(key)))}>
          {t('flt_reset', 'Reset filters')}
        </Button>
      )}
    </div>
  )
}
