import { type Translate } from '../../lib/i18n'
import { type TeamPart, type MatchBundle } from './model'
import { RoundFlow } from './RoundFlow'
import { TeamCompare } from './TeamCompare'
import { TeamTables } from './TeamTables'
import { groupSideWins } from './sideScores'

export function Overview({
  data,
  demoId,
  onPlayer,
  t,
}: {
  data: MatchBundle['tabs']['overview']
  demoId: string
  onPlayer: (sid: string) => void
  t: Translate
}) {
  if (!data.table) return <div className="state-panel">{t('no_data', 'No data for the selected filters.')}</div>
  const head = (part: TeamPart | null) => {
    if (!part) return null
    const score = data.scores[part.team]
    const other = Object.entries(data.scores).find(([team]) => team !== part.team)?.[1]?.score ?? 0
    return (
      <div className="team-head">
        <h3>
          <strong className={score && score.score > other ? 'won' : undefined}>{score?.score ?? '—'}</strong> {part.name}
        </h3>
        <div className="side-parts" title={t('ov_parts_help', 'Rounds won per side')}>
          {score &&
            groupSideWins(score.parts).map(([side, n]) => (
              <span key={side} className={`side-badge ${side.toLowerCase()}`}>
                {side} · {n}
              </span>
            ))}
        </div>
      </div>
    )
  }
  return (
    <>
      <RoundFlow rounds={data.rounds} teams={data.table.parts} demoId={demoId} t={t} />
      <TeamCompare table={data.table} t={t} />
      <TeamTables table={data.table} t={t} head={head} settingsKey="match-overview" onRowClick={(row) => onPlayer(row.k)} />
      <p className="table-hint">{t('match_click_player', 'Click a player to look at the match from their side.')}</p>
    </>
  )
}
