import { Button, Select } from './Controls'
import { SideFilter } from './SideFilter'
import { CheckList, DateRangeFields, FilterSelect, WeaponClassList } from './FilterFields'
import { prettyMap } from '../lib/cells'
import { useEffect } from 'react'
import { useTranslations, type Translate } from '../lib/i18n'
import { useFilterParams } from '../lib/params'
import { MatchWindow } from './MatchWindow'

interface Props {
  bundle?: {
    player?: string | null
    players?: Record<string, string>
    filter_options?: { maps: string[]; weapons: string[]; classes: string[]; weapon_classes?: Record<string, string> }
  }
}

export function DashboardControls({ bundle }: Props) {
  const players = bundle?.players ?? {}
  const selectedPlayer = bundle?.player ?? ''
  const { params, commit, set } = useFilterParams()
  const { t } = useTranslations()
  const period = params.get('period') ?? 'last_n'
  const lastN = Number(params.get('last_n') ?? 10)
  const setPeriod = (value: number | 'all') =>
    commit((next) => {
      next.delete('date_from')
      next.delete('date_to')
      if (value === 'all') {
        next.set('period', 'all')
        next.delete('last_n')
      } else {
        next.set('period', 'last_n')
        next.set('last_n', String(value))
      }
    })
  useEffect(() => {
    if (period === '7d' || period === '30d' || period === '90d') {
      commit((next) => {
        next.delete('period')
        next.delete('last_n')
        next.delete('date_from')
        next.delete('date_to')
      })
    }
  }, [period, commit])

  return (
    <div className="dashboard-controls">
      <PlayerSelect players={players} selected={selectedPlayer} value={params.get('player')} onChange={(id) => set('player', id)} />
      <MatchWindow
        period={period}
        lastN={lastN}
        onSelect={setPeriod}
        matchLabel={t('dash_matches_n', 'matches')}
        allLabel={t('dash_all_matches', 'All matches')}
        ariaLabel={t('match_window', 'Match window')}
      />
      <CustomPeriod t={t} />
    </div>
  )
}

// custom window: a date range picked in the popover
function CustomPeriod({ t }: { t: Translate }) {
  const { params, commit } = useFilterParams()
  const period = params.get('period') ?? 'last_n'
  const customActive = period === 'dates'
  const setDates = (from: string, to: string) =>
    commit((next) => {
      if (from || to) {
        if (from) next.set('date_from', from)
        else next.delete('date_from')
        if (to) next.set('date_to', to)
        else next.delete('date_to')
        next.set('period', 'dates')
        next.delete('last_n')
      } else {
        next.delete('date_from')
        next.delete('date_to')
        next.set('period', 'last_n')
        if (!next.has('last_n')) next.set('last_n', '10')
      }
    })
  return (
    <details className="filter-popover period-custom">
      <summary className={customActive ? 'selected' : undefined}>
        <span className="filter-summary-text">
          {t('mflt_p_custom', 'Custom')}
          {customActive && ` · ${t('mflt_range', 'Dates')}`}
        </span>
      </summary>
      <div className="filter-panel period-custom-panel">
        <DateRangeFields
          from={params.get('date_from') ?? ''}
          to={params.get('date_to') ?? ''}
          onChange={setDates}
          t={t}
        />
      </div>
    </details>
  )
}

const DASHBOARD_FILTER_KEYS = ['side', 'maps', 'weapons', 'classes', 'duel_type', 'distance_min', 'distance_max']

/** The module pages' filter bar: every group is its own selector or switch, inline.
 `groups` limits which filters a page shows - duel-level picks only make sense
 where the module actually draws duel data. */
export function DashboardFilters({ bundle, groups }: Props & { groups?: readonly string[] }) {
  const { maps = [], weapons = [], weapon_classes: weaponClasses = {} } = bundle?.filter_options ?? {}
  const { params, set, commit } = useFilterParams()
  const { t } = useTranslations()
  const duelType = params.get('duel_type') ?? 'all'
  const weaponsActive = params.getAll('weapons').length + params.getAll('classes').length
  const filtersActive =
    (params.get('side') ?? 'All') !== 'All' ||
    duelType !== 'all' ||
    ['maps', 'weapons', 'classes', 'distance_min', 'distance_max'].some((key) => params.has(key))
  const show = (group: string) => !groups || groups.includes(group)
  return (
    <div className="filter-bar dashboard-filter-bar">
      {show('side') && <SideFilter value={params.get('side') ?? 'All'} onChange={(value) => set('side', value)} />}
      {show('maps') && maps.length > 0 && (
        <FilterSelect label={t('flt_map', 'Map')} count={params.getAll('maps').length}>
          <CheckList name="maps" options={maps.map((map) => ({ value: map, label: prettyMap(map) }))} />
        </FilterSelect>
      )}
      {show('weapons') && weapons.length > 0 && (
        <FilterSelect label={t('flt_weapons', 'Weapon')} count={weaponsActive} className="weapon-select-panel">
          <WeaponClassList weapons={weapons} weaponClasses={weaponClasses} />
        </FilterSelect>
      )}
      {show('duel_type') && (
        <div className="period-switch duel-type-filter" aria-label={t('flt_duel_type', 'Duel type')}>
          {(
            [
              ['all', 'all', 'All'],
              ['opening', 'flt_opening', 'Opening'],
              ['trades', 'flt_trades', 'Trades'],
              ['other', 'flt_other', 'Other'],
            ] as const
          ).map(([id, key, fallback]) => (
            <Button
              variant="unstyled"
              key={id}
              aria-pressed={duelType === id}
              className={duelType === id ? 'selected' : ''}
              onClick={() => set('duel_type', id)}
            >
              {t(key, fallback)}
            </Button>
          ))}
        </div>
      )}
      <Button
        className="filter-reset"
        disabled={!filtersActive}
        onClick={() => commit((next) => DASHBOARD_FILTER_KEYS.forEach((key) => next.delete(key)))}
      >
        {t('flt_reset', 'Reset filters')}
      </Button>
    </div>
  )
}

function PlayerSelect({
  players,
  selected,
  value,
  onChange,
}: {
  players: Record<string, string>
  selected: string
  value: string | null
  onChange: (id: string) => void
}) {
  const { t } = useTranslations()
  if (Object.keys(players).length <= 1) return null
  return (
    <Select
      aria-label={t('col_player', 'Player')}
      value={value || selected || Object.keys(players)[0] || ''}
      onChange={(event) => onChange(event.target.value)}
    >
      {selected && !players[selected] && <option value={selected}>{selected}</option>}
      {Object.entries(players).map(([id, name]) => (
        <option key={id} value={id}>
          {name}
        </option>
      ))}
    </Select>
  )
}
