import { type Translate } from '../../lib/i18n'
import { type TeamPart, type MatchBundle } from './model'
import { TeamTables } from './TeamTables'
import { groupSideWins } from './sideScores'

export function Overview({ data, t }: { data: MatchBundle['tabs']['overview']; t: Translate }) {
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
      <TeamTables table={data.table} t={t} head={head} settingsKey="match-overview" />
      <section className="content-section">
        <div className="section-heading">
          <h2>{t('round_results', 'Round results')}</h2>
          <span>
            {data.rounds.length} {t('rounds', 'rounds')}
          </span>
        </div>
        <div className="round-strip">
          {data.rounds.map((round) => (
            <span
              key={String(round.round)}
              title={`${t('col_round', 'Round')} ${String(round.round)} · ${String(round.reason ?? 'unknown')}`}
              className={`round-dot ${round.winner === 'CT' ? 'ct' : round.winner === 'T' ? 't' : 'unknown'}`}
            >
              {String(round.round)}
            </span>
          ))}
        </div>
      </section>
    </>
  )
}
