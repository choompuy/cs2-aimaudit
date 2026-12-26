import { type Translate } from '../../lib/i18n'
import { type TablePayload } from '../../components/DataTable'
import { standing } from './lobby'

/** [column of the table, true when less is better] */
export type StripColumn = [string, boolean?]

/** The picked player's numbers, each with the place among everybody in the match. */
export function PlayerStrip({
  table,
  player,
  columns,
  t,
}: {
  table: TablePayload | null | undefined
  player: string
  columns: StripColumn[]
  t: Translate
}) {
  if (!table) return null
  const stats = columns.flatMap(([column, lower]) => {
    const stat = standing(table, player, column, lower)
    return stat ? [{ column, ...stat }] : []
  })
  if (!stats.length) return null
  return (
    <ul className="player-strip" aria-label={t('match_player_numbers', "Player's numbers")}>
      {stats.map((stat) => {
        const rank = stat.level ? '' : stat.place === 1 ? 'first' : stat.place <= 3 ? 'top' : stat.place > stat.of - 3 ? 'low' : ''
        return (
          <li key={stat.column} className={rank}>
            <span>{stat.label}</span>
            <b>{stat.text}</b>
            <small>{t('match_place', 'place {place} of {of}').replace('{place}', String(stat.place)).replace('{of}', String(stat.of))}</small>
            <span className="lobby-line" aria-hidden="true">
              {stat.marks.map((mark) => (
                <i key={mark.sid} className={mark.sid === player ? 'me' : undefined} style={{ left: `${mark.at * 100}%` }} />
              ))}
            </span>
          </li>
        )
      })}
    </ul>
  )
}
