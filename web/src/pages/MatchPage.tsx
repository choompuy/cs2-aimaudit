import { Link, useParams, useSearchParams } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { api } from '../lib/api'
import { useTranslations, type Translate } from '../lib/i18n'
import { MATCH_FILTER_KEYS, MatchControls } from '../components/MatchControls'
import { type MatchBundle, tabs, type MatchTab } from './match/model'
import { withoutDuel } from './match/replayParams'
import { MatchHero } from './match/MatchHero'
import { Overview } from './match/OverviewTab'
import { Shooting } from './match/ShootingTab'
import { Duels } from './match/DuelsTab'
import { Utility } from './match/UtilityTab'
import { MapPoints } from './match/MapTab'
import { Replay } from './match/ReplayTab'

export function MatchPage() {
  const { demoId = '', tab: rawTab = 'overview' } = useParams()
  const { t, language } = useTranslations()
  const [searchParams] = useSearchParams()
  const filterParams = new URLSearchParams({ lang: language })
  MATCH_FILTER_KEYS.forEach((key) => searchParams.getAll(key).forEach((value) => filterParams.append(key, value)))
  const filterKey = filterParams.toString()
  const activeTab: MatchTab = tabs.includes(rawTab as MatchTab) ? (rawTab as MatchTab) : 'overview'
  const query = useQuery({
    queryKey: ['match', demoId, filterKey],
    queryFn: () => api<MatchBundle>(`/api/matches/${encodeURIComponent(demoId)}/bundle?${filterKey}`),
    enabled: Boolean(demoId),
    placeholderData: (previous) => previous,
  })
  return (
    <>
      <div className="match-back">
        <Link to="/matches">← {t('back_to_matches', 'Back to matches')}</Link>
      </div>
      {query.isLoading && <div className="state-panel">{t('loading', 'Analyzing demo…')}</div>}
      {query.error && <div className="state-panel state-error">{query.error.message}</div>}
      {query.data && (
        <>
          <MatchHero bundle={query.data} t={t} />
          <div className="match-tabs-row">
            <nav className="match-tabs" aria-label={t('match_tabs', 'Match analysis tabs')}>
              {tabs.map((item) => (
                <Link
                  key={item}
                  to={`/match/${encodeURIComponent(demoId)}/${item}?${withoutDuel(searchParams).toString()}`}
                  className={item === activeTab ? 'selected' : ''}
                >
                  {t(`tab_${item}`, item === 'replay' ? '2D replay' : item)}
                </Link>
              ))}
            </nav>
            <MatchControls rounds={query.data.match.rounds} weapons={query.data.filter_options.weapons} classes={query.data.filter_options.classes} />
          </div>
          <MatchTabContent tab={activeTab} bundle={query.data} demoId={demoId} t={t} />
        </>
      )}
    </>
  )
}

function MatchTabContent({ tab, bundle, demoId, t }: { tab: MatchTab; bundle: MatchBundle; demoId: string; t: Translate }) {
  switch (tab) {
    case 'overview':
      return <Overview data={bundle.tabs.overview} t={t} />
    case 'shooting':
      return <Shooting data={bundle.tabs.shooting} t={t} />
    case 'duels':
      return <Duels data={bundle.tabs.duels} demoId={demoId} t={t} />
    case 'utility':
      return <Utility data={bundle.tabs.utility} t={t} />
    case 'map':
      return <MapPoints data={bundle.tabs.map} demoId={demoId} player={bundle.player} t={t} />
    case 'replay':
      return <Replay demoId={demoId} rounds={bundle.tabs.replay.rounds} />
  }
}
