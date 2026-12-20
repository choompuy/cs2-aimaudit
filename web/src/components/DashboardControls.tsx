import { SideFilter } from './SideFilter'
import { prettyMap } from '../lib/cells'
import type { CSSProperties } from 'react'
import { useEffect } from 'react'
import { useTranslations } from '../lib/i18n'
import { useFilterParams } from '../lib/params'
import { MatchWindow } from './MatchWindow'

const FILTER_KEYS = ['side', 'maps', 'weapons', 'classes', 'duel_type', 'distance_min', 'distance_max']
interface Props {
  bundle?: {
    player?: string | null
    players?: Record<string, string>
    filter_options?: { maps: string[]; weapons: string[]; weapon_icons?: Record<string, [string, number, number]>; classes: string[] }
  }
}

export function DashboardControls({ bundle }: Props) {
  const players = bundle?.players ?? {}
  const selectedPlayer = bundle?.player ?? ''
  const { maps = [], weapons = [], weapon_icons: weaponIcons = {}, classes = [] } = bundle?.filter_options ?? {}
  const { params, commit, set, count } = useFilterParams()
  const { t } = useTranslations()
  const period = params.get('period') ?? 'last_n'
  const lastN = Number(params.get('last_n') ?? 10)
  const active = count(FILTER_KEYS)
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
    if (period === '7d' || period === '30d' || period === '90d' || period === 'dates') {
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
      <details className="filter-popover">
        <summary>
          {t('flt_filters', 'Filters')}
          {active ? ` · ${active}` : ''}
        </summary>
        <FilterPanel maps={maps} weapons={weapons} weaponIcons={weaponIcons} classes={classes} />
      </details>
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
    <select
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
    </select>
  )
}

type FilterOptions = NonNullable<NonNullable<Props['bundle']>['filter_options']>

// the filter popover's body: side, maps, weapons, classes, duel type, distance
function FilterPanel({
  maps,
  weapons,
  weaponIcons,
  classes,
}: {
  maps: string[]
  weapons: string[]
  weaponIcons: NonNullable<FilterOptions['weapon_icons']>
  classes: string[]
}) {
  const { params, commit, set, setMany } = useFilterParams()
  const { t } = useTranslations()
  const selectedWeapons = params.getAll('weapons')
  return (
    <div className="filter-panel dashboard-filter-panel">
      <SideFilter value={params.get('side') ?? 'All'} onChange={(value) => set('side', value)} />
      <label>
        {t('flt_map', 'Map')}
        <select
          multiple
          size={Math.min(Math.max(maps.length, 2), 5)}
          value={params.getAll('maps')}
          onChange={(event) =>
            setMany(
              'maps',
              Array.from(event.target.selectedOptions, (option) => option.value),
            )
          }
        >
          {maps.map((map) => (
            <option key={map} value={map}>
              {prettyMap(map)}
            </option>
          ))}
        </select>
      </label>
      <fieldset className="weapon-filter">
        <legend>{t('flt_weapons', 'Weapon')}</legend>
        <div className="weapon-options">
          {weapons.map((weapon) => (
            <button
              type="button"
              key={weapon}
              className={`weapon-option${selectedWeapons.includes(weapon) ? ' selected' : ''}`}
              aria-label={weaponLabel(weapon, t)}
              aria-pressed={selectedWeapons.includes(weapon)}
              title={weaponLabel(weapon, t)}
              onClick={() => {
                const next = selectedWeapons.includes(weapon) ? selectedWeapons.filter((item) => item !== weapon) : [...selectedWeapons, weapon]
                setMany('weapons', next)
              }}
            >
              <WeaponIcon weapon={weapon} icon={weaponIcons[weapon]} />
            </button>
          ))}
        </div>
      </fieldset>
      <label>
        {t('flt_weapon_class', 'Weapon class')}
        <select
          multiple
          size={4}
          value={params.getAll('classes')}
          onChange={(event) =>
            setMany(
              'classes',
              Array.from(event.target.selectedOptions, (option) => option.value),
            )
          }
        >
          {classes.map((value) => (
            <option key={value} value={value}>
              {t(`wc_${value}`, value)}
            </option>
          ))}
        </select>
      </label>
      <label>
        {t('flt_duel_type', 'Duel type')}
        <select value={params.get('duel_type') ?? 'all'} onChange={(event) => set('duel_type', event.target.value)}>
          <option value="all">{t('all', 'All')}</option>
          <option value="opening">{t('flt_opening', 'Opening')}</option>
          <option value="trades">{t('flt_trades', 'Trades')}</option>
          <option value="other">{t('flt_other', 'Other')}</option>
        </select>
      </label>
      <div className="filter-distance">
        <label>
          {t('flt_min_distance', 'Min distance')}
          <input
            type="number"
            min="0"
            step="50"
            placeholder={t('min', 'Min')}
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
            placeholder={t('max', 'Max')}
            value={params.get('distance_max') ?? ''}
            onChange={(event) => set('distance_max', event.target.value)}
          />
        </label>
      </div>
      <button
        className="filter-reset"
        onClick={() =>
          commit((next) => {
            ;[...next.keys()].forEach((key) => {
              if (key !== 'player') next.delete(key)
            })
          })
        }
      >
        {t('flt_reset', 'Reset filters')}
      </button>
    </div>
  )
}

function weaponLabel(weapon: string, t: (key: string, fallback: string) => string) {
  const key = weapon.toLowerCase().replace(/^weapon_/, '')
  return t(`weapon_${key}`, weapon.toUpperCase())
}

function WeaponIcon({ weapon, icon }: { weapon: string; icon?: [string, number, number] }) {
  if (!icon) return <span className="weapon-icon-fallback">{weapon.toUpperCase().slice(0, 3)}</span>
  return (
    <span
      aria-hidden="true"
      className="weapon-icon"
      style={{ '--weapon-icon': `url("${icon[0]}")`, '--weapon-ar': icon[1] / Math.max(icon[2], 1) } as CSSProperties}
    />
  )
}
