import { Link, useParams } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { api } from '../lib/api'
import { useTranslations, type Translate } from '../lib/i18n'
import { Icon } from '../components/Icon'
import { FilterParamsProvider, useMatchFilterParams } from '../lib/params'
import { usePersistentState } from '../hooks/usePersistentState'
import { type MatchBundle, tabs, type MatchTab } from './match/model'
import { useReplayTarget } from './match/replayTarget'
import { MatchControls, MATCH_FILTER_KEYS } from '../components/MatchControls'
import { MatchHero } from './match/MatchHero'
import { PlayerStrip, type StripColumn } from './match/PlayerStrip'
import { Overview } from './match/OverviewTab'
import { Shooting } from './match/ShootingTab'
import { Duels } from './match/DuelsTab'
import { Utility } from './match/UtilityTab'
import { MapPoints } from './match/MapTab'
import { Replay } from './match/ReplayTab'

// the picked player and the filters a shared view may carry; forwarded to the bundle query
export function MatchPage() {
  const { demoId = '', tab: rawTab = 'overview' } = useParams()
  const { t, language } = useTranslations()
  const matchParams = useMatchFilterParams()
  const clearDuel = useReplayTarget((state) => state.clearDuel)
  // the picked player is remembered per match
  const [player, setPlayer] = usePersistentState<string>(`match.player.${demoId}`, '')
  const pickPlayer = (sid: string) => {
    setPlayer(sid)
    clearDuel()
  }
  const filterParams = new URLSearchParams({ lang: language })
  if (player) filterParams.set('player', player)
  MATCH_FILTER_KEYS.forEach((key) => matchParams.params.getAll(key).forEach((value) => filterParams.append(key, value)))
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
        <Link to="/matches">
          <Icon name="arrow-left" size={14} /> {t('back_to_matches', 'Back to matches')}
        </Link>
      </div>
      {query.isLoading && <div className="state-panel">{t('loading', 'Analyzing demo…')}</div>}
      {query.error && <div className="state-panel state-error">{query.error.message}</div>}
      {query.data && (
        <FilterParamsProvider api={matchParams}>
          <MatchHero bundle={query.data} onPlayer={pickPlayer} t={t} />
          <div className="match-tabs-row">
            <nav className="match-tabs" aria-label={t('match_tabs', 'Match analysis tabs')}>
              {tabs.map((item) => (
                <Link
                  key={item}
                  to={`/match/${encodeURIComponent(demoId)}/${item}`}
                  onClick={clearDuel}
                  className={item === activeTab ? 'selected' : ''}
                >
                  {t(`tab_${item}`, item === 'replay' ? '2D replay' : item)}
                </Link>
              ))}
            </nav>
            <MatchControls
              rounds={query.data.match.rounds}
              weapons={query.data.filter_options.weapons}
              weaponClasses={query.data.filter_options.weapon_classes}
            />
          </div>
          <MatchTabContent tab={activeTab} bundle={query.data} demoId={demoId} onPlayer={pickPlayer} t={t} />
        </FilterParamsProvider>
      )}
    </>
  )
}

type ContentProps = { tab: MatchTab; bundle: MatchBundle; demoId: string; onPlayer: (sid: string) => void; t: Translate }

function MatchTabContent({ tab, bundle, demoId, onPlayer, t }: ContentProps) {
  const { overview, utility } = bundle.tabs
  const strip = (table: typeof overview.table, columns: StripColumn[]) => (
    <PlayerStrip
      table={table}
      player={bundle.player}
      roster={bundle.roster}
      teams={overview.table?.parts ?? []}
      columns={columns}
      onPlayer={onPlayer}
      t={t}
    />
  )
  switch (tab) {
    case 'overview':
      return (
        <>
          {strip(overview.table, [['rating'], ['kills'], ['deaths', true], ['adr'], ['kast'], ['hs_kills']])}
          <Overview data={overview} onPlayer={onPlayer} t={t} faceit={bundle.faceit} player={bundle.player} roster={bundle.roster} />
        </>
      )
    case 'shooting':
      return (
        <>
          {strip(overview.table, [['accuracy'], ['first_acc'], ['hs_hits'], ['aim_err', true], ['moving', true], ['risky', true]])}
          <Shooting data={bundle.tabs.shooting} t={t} />
        </>
      )
    case 'duels':
      return (
        <>
          {strip(overview.table, [['open_rate'], ['first_shot'], ['aim_err', true], ['duration', true], ['kills'], ['deaths', true]])}
          <Duels data={bundle.tabs.duels} demoId={demoId} player={bundle.roster.find((p) => p.sid === bundle.player)?.name ?? ''} t={t} />
        </>
      )
    case 'utility':
      return (
        <>
          {strip(utility.table, [['u_thrown'], ['u_ef'], ['u_blind'], ['u_fa'], ['u_he_dmg'], ['u_fire_dmg']])}
          <Utility data={utility} t={t} />
        </>
      )
    case 'map':
      return <MapPoints data={bundle.tabs.map} demoId={demoId} player={bundle.player} replay={bundle.tabs.duels.replay} t={t} />
    case 'replay':
      return <Replay demoId={demoId} rounds={bundle.tabs.replay.rounds} />
  }
}
