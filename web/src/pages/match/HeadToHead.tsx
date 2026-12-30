import { Panel } from '../../components/viz'
import { type Translate } from '../../lib/i18n'
import { type Matchup } from './lobby'

/** Kills to the right, deaths to the left of one axis, one line per opponent or weapon. */
export function HeadToHead({
  title,
  items,
  selected,
  onSelect,
  onHover,
  t,
}: {
  title: string
  items: Matchup[]
  selected?: string | null
  /** makes the lines buttons; picking the selected one again clears the pick */
  onSelect?: (name: string | null) => void
  onHover?: (name: string | null) => void
  t: Translate
}) {
  if (!items.length) return null
  const most = Math.max(...items.flatMap((i) => [i.kills, i.deaths]), 1)
  return (
    <Panel className="head-to-head" title={title} aside={`${t('result_death', 'Deaths')} · ${t('result_kill', 'Kills')}`}>
      <ul>
        {items.map((item) => (
          <li
            key={item.name}
            className={onSelect ? (selected === item.name ? 'pickable selected' : 'pickable') : undefined}
            onClick={onSelect && (() => onSelect(selected === item.name ? null : item.name))}
            onMouseEnter={onHover && (() => onHover(item.name))}
            onMouseLeave={onHover && (() => onHover(null))}
          >
            <b className="down">{item.deaths}</b>
            <span className="h2h-bar left">
              <i style={{ width: `${(item.deaths / most) * 100}%` }} />
            </span>
            {onSelect ? (
              <button type="button" className="h2h-name" aria-pressed={selected === item.name}>
                {item.name}
              </button>
            ) : (
              <span className="h2h-name">{item.name}</span>
            )}
            <span className="h2h-bar">
              <i style={{ width: `${(item.kills / most) * 100}%` }} />
            </span>
            <b className="up">{item.kills}</b>
          </li>
        ))}
      </ul>
    </Panel>
  )
}
