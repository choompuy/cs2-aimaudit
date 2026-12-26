import { Select } from '../../components/Controls'
import { MapIcon } from '../../components/MapIcon'
import { type Translate } from '../../lib/i18n'
import { useMapArtwork } from '../../lib/mapArtwork'
import { standing } from './lobby'
import { type MatchBundle, prettyMap } from './model'

const RESULT_LABEL: Record<string, [string, string]> = { win: ['hero_win', 'Victory'], loss: ['hero_loss', 'Defeat'], tie: ['hero_tie', 'Draw'] }

/** The scoreboard of the match: teams and score, who is being looked at, the three best ratings. */
export function MatchHero({ bundle, onPlayer, t }: { bundle: MatchBundle; onPlayer: (sid: string) => void; t: Translate }) {
  const { hero, table } = bundle.tabs.overview
  const { artOf } = useMapArtwork(bundle.match.map ? [bundle.match.map] : [])
  const artwork = artOf(bundle.match.map)
  const result = hero?.result ?? null
  const picked = bundle.roster.find((p) => p.sid === bundle.player)
  const teams = [...new Set(bundle.roster.map((p) => p.team))]
  const teamName = (team: string) => table?.parts.find((p) => p.team === team)?.name ?? team
  const best = table
    ? bundle.roster
        .flatMap((player) => {
          const rating = standing(table, player.sid, 'rating')
          return rating ? [{ ...player, ...rating }] : []
        })
        .sort((a, b) => a.place - b.place)
        .slice(0, 3)
    : []
  const meta = `${bundle.match.rounds} ${t('rounds', 'rounds')} · ${bundle.match.tickrate} ${t('ticks', 'tick')}`
  return (
    <header className={`match-hero ${result ?? 'none'}${artwork?.background ? ' match-hero--scene' : ''}`}>
      {artwork?.background && <div className="match-hero-bg" style={{ backgroundImage: `url(${artwork.background})` }} />}
      <div className="match-hero-main">
        <h1 className="map-identity">
          <MapIcon src={artwork?.icon} />
          {prettyMap(bundle.match.map)}
          <small>{meta}</small>
        </h1>
        {hero?.score != null && hero.opp != null && (
          <div className="match-hero-title">
            <span className="hero-team">{hero.team_name}</span>
            <span className="match-score">
              <b>{hero.score}</b>
              <i>:</i>
              <b>{hero.opp}</b>
            </span>
            <span className="hero-team">{hero.opp_name}</span>
            {result && <span className="match-result">{t(...RESULT_LABEL[result])}</span>}
          </div>
        )}
        <label className="hero-player">
          <span>{t('dash_player', 'Player')}</span>
          <Select value={bundle.player} onChange={(event) => onPlayer(event.target.value)}>
            {teams.map((team) => (
              <optgroup key={team} label={teamName(team)}>
                {bundle.roster
                  .filter((p) => p.team === team)
                  .map((p) => (
                    <option key={p.sid} value={p.sid}>
                      {p.me ? `${p.name} (${t('match_you', 'you')})` : p.name}
                    </option>
                  ))}
              </optgroup>
            ))}
          </Select>
        </label>
      </div>
      <ol className="match-podium" aria-label={t('match_best', 'Best ratings')}>
        {best.map((player) => (
          <li
            key={player.sid}
            className={[player.sid === bundle.player ? 'me' : '', picked && player.team !== picked.team ? 'enemy' : ''].join(' ').trim()}
          >
            <span className="podium-rank">{player.place}</span>
            <button type="button" className="podium-name" onClick={() => onPlayer(player.sid)}>
              <strong>{player.name}</strong>
              <small>{teamName(player.team)}</small>
            </button>
            <b className="podium-rating">{player.text}</b>
          </li>
        ))}
      </ol>
    </header>
  )
}
