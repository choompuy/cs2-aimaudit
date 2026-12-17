import { useTranslations } from '../lib/i18n'
import { selectedValues, useFilterParams } from '../lib/params'

export const MATCH_FILTER_KEYS = ['side', 'round_from', 'round_to', 'weapons', 'classes', 'results', 'distance_min', 'distance_max']

export function MatchControls({ rounds, weapons, classes }: { rounds: number; weapons: string[]; classes: string[] }) {
  const { params, commit, set, setMany, count } = useFilterParams()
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
        <label>
          {t('flt_side', 'Side')}
          <select value={params.get('side') ?? 'All'} onChange={(event) => set('side', event.target.value)}>
            <option value="All">{t('flt_side_both', 'Both sides')}</option>
            <option value="CT">{t('side_ct', 'CT')}</option>
            <option value="T">{t('side_t', 'T')}</option>
          </select>
        </label>
        <div className="filter-distance">
          <label>
            {t('match_round_from', 'Round from')}
            <input
              type="number"
              min="1"
              max={rounds}
              value={params.get('round_from') ?? ''}
              onChange={(event) => setRound('round_from', event.target.value)}
            />
          </label>
          <label>
            {t('match_round_to', 'Round to')}
            <input
              type="number"
              min="1"
              max={rounds}
              value={params.get('round_to') ?? ''}
              onChange={(event) => setRound('round_to', event.target.value)}
            />
          </label>
        </div>
        <label>
          {t('flt_weapons', 'Weapon')}
          <select multiple size={5} value={params.getAll('weapons')} onChange={(event) => setMany('weapons', selectedValues(event.target))}>
            {weapons.map((weapon) => (
              <option key={weapon} value={weapon}>
                {weapon}
              </option>
            ))}
          </select>
        </label>
        <label>
          {t('flt_weapon_class', 'Weapon class')}
          <select multiple size={4} value={params.getAll('classes')} onChange={(event) => setMany('classes', selectedValues(event.target))}>
            {classes.map((value) => (
              <option key={value} value={value}>
                {t(`wc_${value}`, value)}
              </option>
            ))}
          </select>
        </label>
        <label>
          {t('match_result', 'Result')}
          <select multiple size={2} value={params.getAll('results')} onChange={(event) => setMany('results', selectedValues(event.target))}>
            <option value="kill">{t('res_kill', 'Kill')}</option>
            <option value="death">{t('res_death', 'Death')}</option>
          </select>
        </label>
        <div className="filter-distance">
          <label>
            {t('flt_min_distance', 'Min distance')}
            <input
              type="number"
              min="0"
              step="50"
              value={params.get('distance_min') ?? ''}
              onChange={(event) => set('distance_min', event.target.value)}
            />
          </label>
          <label>
            {t('flt_max_distance', 'Max distance')}
            <input
              type="number"
              min="0"
              step="50"
              value={params.get('distance_max') ?? ''}
              onChange={(event) => set('distance_max', event.target.value)}
            />
          </label>
        </div>
        <button className="filter-reset" onClick={() => commit((next) => MATCH_FILTER_KEYS.forEach((key) => next.delete(key)))}>
          {t('flt_reset', 'Reset filters')}
        </button>
      </div>
    </details>
  )
}
