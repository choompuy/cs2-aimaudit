import { Panel } from '../../components/viz'
import { type Translate } from '../../lib/i18n'
import { type Matchup } from './lobby'

/** Kills to the right, deaths to the left of one axis, one line per opponent or weapon. */
export function HeadToHead({ title, items, t }: { title: string; items: Matchup[]; t: Translate }) {
  if (!items.length) return null
  const most = Math.max(...items.flatMap((i) => [i.kills, i.deaths]), 1)
  return (
    <Panel className="head-to-head" title={title} aside={`${t('result_death', 'Deaths')} · ${t('result_kill', 'Kills')}`}>
      <ul>
        {items.map((item) => (
          <li key={item.name}>
            <b className="down">{item.deaths}</b>
            <span className="h2h-bar left">
              <i style={{ width: `${(item.deaths / most) * 100}%` }} />
            </span>
            <span className="h2h-name">{item.name}</span>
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
