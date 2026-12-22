import { Button, Input } from './Controls'
import { SideFilter } from './SideFilter'
import { DistanceRange, MultiSelect } from './FilterFields'
import { useTranslations } from '../lib/i18n'
import { useFilterParams } from '../lib/params'

export const MATCH_FILTER_KEYS = ['side', 'round_from', 'round_to', 'weapons', 'classes', 'results', 'distance_min', 'distance_max']

export function MatchControls({ rounds, weapons, classes }: { rounds: number; weapons: string[]; classes: string[] }) {
  const { params, commit, set, count } = useFilterParams()
  const { t } = useTranslations()
  // a round range is both ends or none: one end set fills the other with the match edge
  const setRound = (key: 'round_from' | 'round_to', value: string) =>
    commit((next) => {
      if (!value) next.delete(key)
      else next.set(key, value)
      if (key === 'round_from' && value && !next.has('round_to')) next.set('round_to', String(rounds))
      if (key === 'round_to' && value && !next.has('round_from')) next.set('round_from', '1')
      if (!next.has('round_from') || !next.has('round_to')) {
        next.delete('round_from')
        next.delete('round_to')
      }
    })
  const active = count(MATCH_FILTER_KEYS)
  return (
    <details className="filter-popover match-filter-popover">
      <summary>
        {t('flt_filters', 'Filters')}
        {active ? ` (${active})` : ''}
      </summary>
      <div className="filter-panel match-filter-panel">
        <SideFilter value={params.get('side') ?? 'All'} onChange={(value) => set('side', value)} />
        <div className="filter-distance">
          <label>
            {t('match_round_from', 'Round from')}
            <Input
              type="number"
              min="1"
              max={rounds}
              value={params.get('round_from') ?? ''}
              onChange={(event) => setRound('round_from', event.target.value)}
            />
          </label>
          <label>
            {t('match_round_to', 'Round to')}
            <Input
              type="number"
              min="1"
              max={rounds}
              value={params.get('round_to') ?? ''}
              onChange={(event) => setRound('round_to', event.target.value)}
            />
          </label>
        </div>
        <MultiSelect
          label={t('flt_weapons', 'Weapon')}
          name="weapons"
          size={5}
          options={weapons.map((weapon) => ({ value: weapon, label: weapon }))}
        />
        <MultiSelect
          label={t('flt_weapon_class', 'Weapon class')}
          name="classes"
          size={4}
          options={classes.map((value) => ({ value, label: t(`wc_${value}`, value) }))}
        />
        <MultiSelect
          label={t('match_result', 'Result')}
          name="results"
          size={2}
          options={[
            { value: 'kill', label: t('res_kill', 'Kill') },
            { value: 'death', label: t('res_death', 'Death') },
          ]}
        />
        <DistanceRange />
        <Button className="filter-reset" onClick={() => commit((next) => MATCH_FILTER_KEYS.forEach((key) => next.delete(key)))}>
          {t('flt_reset', 'Reset filters')}
        </Button>
      </div>
    </details>
  )
}
