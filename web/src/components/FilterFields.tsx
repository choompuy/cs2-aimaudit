import type { ReactNode } from 'react'
import { Button, Input } from './Controls'
import { useFilterParams } from '../lib/params'
import { useTranslations } from '../lib/i18n'

/** One filter group as a selector: a summary that opens a small dropdown panel. */
export function FilterSelect({ label, count, className, children }: { label: string; count?: number; className?: string; children: ReactNode }) {
  return (
    <details className={`filter-popover filter-select${className ? ` ${className}` : ''}`}>
      <summary>
        <span className="filter-summary-text">
          {label}
          {count ? ` · ${count}` : ''}
        </span>
      </summary>
      <div className="filter-panel filter-select-panel">{children}</div>
    </details>
  )
}

/** Checkbox list bound to a repeated URL parameter, for use inside FilterSelect. */
export function CheckList({ name, options }: { name: string; options: { value: string; label: string }[] }) {
  const { params, setMany } = useFilterParams()
  const selected = new Set(params.getAll(name))
  return (
    <div className="check-list">
      {options.map((option) => (
        <label key={option.value}>
          <input
            type="checkbox"
            checked={selected.has(option.value)}
            onChange={(event) => {
              const next = new Set(selected)
              if (event.target.checked) next.add(option.value)
              else next.delete(option.value)
              setMany(name, [...next])
            }}
          />
          <span>{option.label}</span>
        </label>
      ))}
    </div>
  )
}

/** Single-choice radio list bound to local state, for use inside FilterSelect. */
export function ChoiceList({
  name,
  options,
  value,
  onChange,
}: {
  name: string
  options: { value: string; label: string }[]
  value: string
  onChange: (value: string) => void
}) {
  return (
    <div className="check-list">
      {options.map((option) => (
        <label key={option.value || 'all'}>
          <input type="radio" name={name} checked={value === option.value} onChange={() => onChange(option.value)} />
          <span>{option.label}</span>
        </label>
      ))}
    </div>
  )
}

/** A small single-choice group rendered as a segmented switch (period-switch style). */
export function ChoiceSwitch({
  label,
  options,
  value,
  onChange,
}: {
  label: string
  options: { value: string; label: string }[]
  value: string
  onChange: (value: string) => void
}) {
  return (
    <div className="period-switch" aria-label={label}>
      {options.map((option) => (
        <Button
          variant="unstyled"
          key={option.value || 'all'}
          aria-pressed={value === option.value}
          className={value === option.value ? 'selected' : ''}
          onClick={() => onChange(option.value)}
        >
          {option.label}
        </Button>
      ))}
    </div>
  )
}

/** Shared custom date period fields. The selected range is always bounded and ordered. */
export function DateRangeFields({
  from,
  to,
  onChange,
  t,
}: {
  from: string
  to: string
  onChange: (from: string, to: string) => void
  t: (key: string, fallback: string) => string
}) {
  const today = () => {
    const date = new Date()
    return `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, '0')}-${String(date.getDate()).padStart(2, '0')}`
  }
  const maxDate = today()
  return (
    <>
      <label>
        {t('flt_from', 'From')}
        <Input
          type="date"
          value={from}
          max={to || maxDate}
          onChange={(event) => {
            const value = event.target.value
            onChange(value, to)
          }}
        />
      </label>
      <label>
        {t('flt_to', 'To')}
        <Input
          type="date"
          value={to}
          min={from || undefined}
          max={maxDate}
          onChange={(event) => {
            const value = event.target.value
            onChange(from, value)
          }}
        />
      </label>
    </>
  )
}

/** Checkbox list bound to local state, for pages without URL filter params. */
export function StateCheckList({
  options,
  selected,
  onChange,
}: {
  options: { value: string; label: string }[]
  selected: ReadonlySet<string>
  onChange: (next: Set<string>) => void
}) {
  return (
    <div className="check-list">
      {options.map((option) => (
        <label key={option.value}>
          <input
            type="checkbox"
            checked={selected.has(option.value)}
            onChange={(event) => {
              const next = new Set(selected)
              if (event.target.checked) next.add(option.value)
              else next.delete(option.value)
              onChange(next)
            }}
          />
          <span>{option.label}</span>
        </label>
      ))}
    </div>
  )
}

const CLASS_ORDER = ['rifle', 'sniper', 'smg', 'pistol', 'shotgun', 'lmg', 'other']

/**
 * Weapons grouped by class inside one selector: a group header toggles the
 * `classes` param, each weapon toggles `weapons` (the backend unions them).
 * Picking every weapon of a class collapses them into the class itself, and
 * clicking a weapon under a checked class expands the class into explicit
 * weapons so that single one can be excluded.
 */
export function WeaponClassList({ weapons, weaponClasses }: { weapons: string[]; weaponClasses: Record<string, string> }) {
  const { params, commit } = useFilterParams()
  const { t } = useTranslations()
  const selectedWeapons = new Set(params.getAll('weapons'))
  const selectedClasses = new Set(params.getAll('classes'))
  const groups = new Map<string, string[]>()
  for (const weapon of weapons) {
    const cls = weaponClasses[weapon] ?? 'other'
    const list = groups.get(cls) ?? []
    list.push(weapon)
    groups.set(cls, list)
  }
  const ordered = [...groups.entries()].sort(([a], [b]) => {
    const rank = (cls: string) => {
      const i = CLASS_ORDER.indexOf(cls)
      return i === -1 ? CLASS_ORDER.length : i
    }
    return rank(a) - rank(b)
  })
  const apply = (nextWeapons: Set<string>, nextClasses: Set<string>) =>
    commit((next) => {
      next.delete('weapons')
      ;[...nextWeapons].forEach((value) => next.append('weapons', value))
      next.delete('classes')
      ;[...nextClasses].forEach((value) => next.append('classes', value))
    })
  const toggleClass = (cls: string, list: string[], checked: boolean) => {
    const nextClasses = new Set(selectedClasses)
    const nextWeapons = new Set(selectedWeapons)
    if (checked) {
      nextClasses.add(cls)
      list.forEach((weapon) => nextWeapons.delete(weapon))
    } else nextClasses.delete(cls)
    apply(nextWeapons, nextClasses)
  }
  const toggleWeapon = (cls: string, list: string[], weapon: string, checked: boolean) => {
    const nextWeapons = new Set(selectedWeapons)
    const nextClasses = new Set(selectedClasses)
    if (nextClasses.has(cls)) {
      // the class is picked as a whole: expand it into explicit weapons so a
      // single one can be excluded (all of them but the clicked one stay on)
      nextClasses.delete(cls)
      list.forEach((item) => {
        if (item !== weapon) nextWeapons.add(item)
      })
    } else if (checked) nextWeapons.add(weapon)
    else nextWeapons.delete(weapon)
    // a fully picked class collapses back into the class filter itself
    for (const [group, items] of ordered) {
      if (!nextClasses.has(group) && items.length > 0 && items.every((item) => nextWeapons.has(item))) {
        items.forEach((item) => nextWeapons.delete(item))
        nextClasses.add(group)
      }
    }
    apply(nextWeapons, nextClasses)
  }
  return (
    <div className="check-list weapon-class-list">
      {ordered.map(([cls, list]) => {
        const classOn = selectedClasses.has(cls)
        return (
          <div className="check-group" key={cls}>
            <label className="check-group-head">
              <input type="checkbox" checked={classOn} onChange={(event) => toggleClass(cls, list, event.target.checked)} />
              <span>{t(`wc_${cls}`, cls)}</span>
            </label>
            {list.map((weapon) => (
              <label className="check-item" key={weapon}>
                <input
                  type="checkbox"
                  checked={classOn || selectedWeapons.has(weapon)}
                  onChange={(event) => toggleWeapon(cls, list, weapon, event.target.checked)}
                />
                <span>{weaponLabel(weapon, t)}</span>
              </label>
            ))}
          </div>
        )
      })}
    </div>
  )
}

export function weaponLabel(weapon: string, t: (key: string, fallback: string) => string) {
  const key = weapon.toLowerCase().replace(/^weapon_/, '')
  return t(`weapon_${key}`, weapon.toUpperCase())
}
