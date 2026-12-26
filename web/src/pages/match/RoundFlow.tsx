import { Link, useSearchParams } from 'react-router-dom'
import { Panel } from '../../components/viz'
import { type Translate } from '../../lib/i18n'
import { type Round, type TeamPart } from './model'
import { withRound } from './replayParams'

/** How the round was won; the text of the reason is in the tooltip. */
const icon = (reason: string | null) =>
  !reason ? '●' : /bomb_exploded|target_bombed/.test(reason) ? '✹' : /defuse/.test(reason) ? '✂' : /time|saved/.test(reason) ? '◷' : '☠'
const HALF = 12

/** Both teams round by round: a filled cell is a won round, in the colour of the side it played. */
export function RoundFlow({ rounds, teams, demoId, t }: { rounds: Round[]; teams: TeamPart[]; demoId: string; t: Translate }) {
  const [params] = useSearchParams()
  if (!rounds.length || teams.length < 2) return null
  return (
    <Panel
      className="round-flow"
      title={t('round_results', 'Round results')}
      aside={
        <>
          <span className="side-key ct">CT</span>
          <span className="side-key t">T</span>
        </>
      }
    >
      <div className="round-flow-scroll">
        {teams.slice(0, 2).map((team) => (
          <div key={team.team} className="round-flow-row">
            <b>{team.name}</b>
            <ol>
              {rounds.map((round) => {
                const won = round.team === team.team
                const side = round.winner === 'CT' ? 'ct' : 't'
                const label = `${t('col_round', 'Round')} ${round.round}: ${round.winner ?? '—'} · ${round.reason ?? ''}`
                return (
                  <li key={round.round} className={round.round === HALF + 1 ? 'half-start' : undefined}>
                    <Link
                      className={won ? `won ${side}` : undefined}
                      to={`/match/${encodeURIComponent(demoId)}/replay?${withRound(params, round.round).toString()}`}
                      title={label}
                      aria-label={label}
                    >
                      {won ? icon(round.reason) : ''}
                    </Link>
                  </li>
                )
              })}
            </ol>
          </div>
        ))}
        <div className="round-flow-row numbers" aria-hidden="true">
          <b />
          <ol>
            {rounds.map((round) => (
              <li key={round.round} className={round.round === HALF + 1 ? 'half-start' : undefined}>
                {round.round}
              </li>
            ))}
          </ol>
        </div>
      </div>
    </Panel>
  )
}
