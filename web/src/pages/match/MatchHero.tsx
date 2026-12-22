import { type Translate } from '../../lib/i18n'
import { type MatchBundle, prettyMap } from './model'

const RESULT_LABEL: Record<string, [string, string]> = { win: ['hero_win', 'Victory'], loss: ['hero_loss', 'Defeat'], tie: ['hero_tie', 'Draw'] }

/** The match header: result, score, the map behind it and the three best ratings. */
export function MatchHero({ bundle, t }: { bundle: MatchBundle; t: Translate }) {
  const hero = bundle.tabs.overview.hero
  const radar = bundle.tabs.map.radar_uri
  const result = hero?.result ?? null
  const meta = [
    bundle.match.map,
    `${bundle.match.rounds} ${t('rounds', 'rounds')}`,
    `${bundle.match.players} ${t('players', 'players')}`,
    `${bundle.match.tickrate} ${t('ticks', 'tick')}`,
  ]
    .filter(Boolean)
    .join(' · ')
  return (
    <header className={`match-hero ${result ?? 'none'}`}>
      {radar && <div className="match-hero-bg" style={{ backgroundImage: `url(${radar})` }} />}
      <div className="match-hero-main">
        <div className="match-hero-title">
          {result && <span className="match-result">{t(...RESULT_LABEL[result])}</span>}
          {hero?.score != null && hero.opp != null && (
            <span className="match-score">
              <b>{hero.score}</b>
              <i>:</i>
              <b>{hero.opp}</b>
            </span>
          )}
        </div>
        <h1>{prettyMap(bundle.match.map)}</h1>
        <p>{meta}</p>
      </div>
    </header>
  )
}
