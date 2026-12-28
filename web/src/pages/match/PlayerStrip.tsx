import { useState, type CSSProperties } from 'react'
import { type TablePayload } from '../../components/DataTable'
import { type Translate } from '../../lib/i18n'
import { standing, type Standing } from './lobby'
import { type RosterPlayer, type TeamPart } from './model'

/** [column of the table, true when less is better] */
export type StripColumn = [string, boolean?]

type Stat = Standing & { column: string }

/** The picked player's numbers. Choosing one lists everybody for it, so the dots get names. */
export function PlayerStrip({
  table,
  player,
  roster,
  teams,
  columns,
  onPlayer,
  t,
}: {
  table: TablePayload | null | undefined
  player: string
  roster: RosterPlayer[]
  teams: TeamPart[]
  columns: StripColumn[]
  onPlayer: (sid: string) => void
  t: Translate
}) {
  const [picked, setPicked] = useState<string | null>(null)
  const [hover, setHover] = useState<string | null>(null)
  if (!table) return null
  const stats: Stat[] = columns.flatMap(([column, lower]) => {
    const stat = standing(table, player, column, lower)
    return stat ? [{ column, ...stat }] : []
  })
  if (!stats.length) return null
  const open = stats.find((s) => s.column === picked) ?? stats[0]
  const nameOf = new Map(roster.map((p) => [p.sid, p.name]))
  const teamIndex = new Map(roster.map((p) => [p.sid, p.team === teams[0]?.team ? 'team-a' : 'team-b']))
  const top = Math.max(...open.marks.map((m) => Math.abs(m.value)), 1e-9)
  const ranked = [...open.marks].sort((a, b) => b.at - a.at)
  return (
    <section className="player-compare" aria-label={t('match_player_numbers', "Player's numbers")}>
      <ul className="player-strip">
        {stats.map((stat) => {
          const rank = stat.level ? '' : stat.place === 1 ? 'first' : stat.place <= 3 ? 'top' : stat.place > stat.of - 3 ? 'low' : ''
          return (
            <li key={stat.column}>
              <button type="button" className={rank} aria-pressed={stat.column === open.column} onClick={() => setPicked(stat.column)}>
                <span className="strip-label">{stat.label}</span>
                <b>{stat.text}</b>
                <small>{t('match_place', 'place {place} of {of}').replace('{place}', String(stat.place)).replace('{of}', String(stat.of))}</small>
                <span className="lobby-line" aria-hidden="true">
                  {stat.marks.map((mark) => (
                    <i
                      key={mark.sid}
                      className={`${teamIndex.get(mark.sid)}${mark.sid === player ? ' me' : ''}${mark.sid === hover ? ' hover' : ''}`}
                      style={{ left: `${mark.at * 100}%`, '--at': `${mark.at * 100}%` } as CSSProperties}
                      data-value={mark.text}
                      data-tip={`${nameOf.get(mark.sid) ?? ''} · ${mark.text}`}
                    />
                  ))}
                </span>
              </button>
            </li>
          )
        })}
      </ul>
      <div className="panel stat-board">
        <div className="panel-head">
          <h3>
            {open.label}: {t('match_everybody', 'everybody')}
          </h3>
          <span>
            {teams.slice(0, 2).map((team, i) => (
              <span key={team.team} className={`team-legend team-${i ? 'b' : 'a'}`}>
                {team.name}
              </span>
            ))}
          </span>
        </div>
        <ol>
          {ranked.map((mark, i) => (
            <li key={mark.sid}>
              <button
                type="button"
                className={`${teamIndex.get(mark.sid)}${mark.sid === player ? ' me' : ''}`}
                onClick={() => onPlayer(mark.sid)}
                onMouseEnter={() => setHover(mark.sid)}
                onMouseLeave={() => setHover(null)}
                onFocus={() => setHover(mark.sid)}
                onBlur={() => setHover(null)}
                title={t('match_click_player', 'Click a player to look at the match from their side.')}
              >
                <span>{i + 1}</span>
                <span className="board-name">{nameOf.get(mark.sid) ?? mark.sid}</span>
                <span className="board-bar">
                  <i style={{ width: `${(Math.abs(mark.value) / top) * 100}%` }} />
                </span>
                <b>{mark.text}</b>
              </button>
            </li>
          ))}
        </ol>
      </div>
    </section>
  )
}
