import { type Translate } from '../../lib/i18n'
import { type RosterPlayer, type TeamPart, type MatchBundle, type PartsTable } from './model'
import { standing } from './lobby'
import { TeamCompare } from './TeamCompare'
import { TeamTables } from './TeamTables'
import { groupSideWins } from './sideScores'

function columnValue(table: PartsTable, sid: string, key: string): number | null {
  const index = table.cols.findIndex((c) => c.k === key)
  if (index < 0) return null
  const row = table.rows.find((r) => r.k === sid)
  const value = row?.c[index]?.[0]
  return typeof value === 'number' && Number.isFinite(value) ? value : null
}

/** Top-3 by rating; equal ratings fall through K/D, ADR, kills so places never repeat. */
function bestPlayers(table: PartsTable, roster: RosterPlayer[]) {
  const metric = (sid: string, key: string) => columnValue(table, sid, key) ?? -Infinity
  return roster
    .flatMap((player) => {
      const rating = columnValue(table, player.sid, 'rating')
      if (rating == null) return []
      return [{ player, rating, text: standing(table, player.sid, 'rating')?.text ?? rating.toFixed(2) }]
    })
    .sort(
      (a, b) =>
        b.rating - a.rating ||
        metric(b.player.sid, 'kd') - metric(a.player.sid, 'kd') ||
        metric(b.player.sid, 'adr') - metric(a.player.sid, 'adr') ||
        metric(b.player.sid, 'kills') - metric(a.player.sid, 'kills') ||
        a.player.name.localeCompare(b.player.name),
    )
    .slice(0, 3)
}

export function Overview({
  data,
  onPlayer,
  t,
  faceit,
  player,
  roster,
}: {
  data: MatchBundle['tabs']['overview']
  onPlayer: (sid: string) => void
  t: Translate
  faceit?: MatchBundle['faceit']
  player?: string
  roster?: RosterPlayer[]
}) {
  if (!data.table) return <div className="state-panel">{t('no_data', 'No data for the selected filters.')}</div>
  const best = roster?.length ? bestPlayers(data.table, roster) : []
  const myTeam = roster?.find((p) => p.sid === player)?.team
  const head = (part: TeamPart | null) => {
    if (!part) return null
    const score = data.scores[part.team]
    const other = Object.entries(data.scores).find(([team]) => team !== part.team)?.[1]?.score ?? 0
    const rating = faceit?.team_rating?.[part.team]?.rating
    const name = faceit?.team_names?.[part.team] || part.name
    return (
      <div className="team-head">
        <h3>
          <strong className={score && score.score > other ? 'won' : undefined}>{score?.score ?? '—'}</strong> {name}
        </h3>

        <div className="team-head-info">
          {rating != null && <span className="team-faceit-rating">{t('faceit_avg', 'Team avg: {elo}').replace('{elo}', String(rating))}</span>}

          <div className="side-parts" title={t('ov_parts_help', 'Rounds won per side')}>
            {score &&
              groupSideWins(score.parts).map(([side, n]) => (
                <span key={side} className={`side-badge ${side.toLowerCase()}`}>
                  {side} · {n}
                </span>
              ))}
          </div>
        </div>
      </div>
    )
  }
  return (
    <>
      <TeamCompare table={data.table} t={t} />
      {best.length > 0 && (
        <ol className="match-podium" aria-label={t('match_best', 'Best ratings')}>
          {best.map(({ player: p, text }) => {
            const cls = [p.sid === player ? 'me' : '', myTeam && p.team !== myTeam ? 'enemy' : ''].join(' ').trim()
            return (
              <li key={p.sid} className={cls || undefined}>
                <button type="button" className="podium-name" onClick={() => onPlayer(p.sid)}>
                  {p.name}
                </button>
                <b className="podium-rating">{text}</b>
              </li>
            )
          })}
        </ol>
      )}
      <TeamTables table={data.table} t={t} head={head} settingsKey="match-overview" onRowClick={(row) => onPlayer(row.k)} faceit={faceit} />
      <p className="table-hint">{t('match_click_player', 'Click a player to look at the match from their side.')}</p>
    </>
  )
}
