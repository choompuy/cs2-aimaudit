import { useDashboardBundle } from '../lib/dashboard'
import { useSearchParams } from 'react-router-dom'
import { useTranslations } from '../lib/i18n'
import { dashboardFilterKey } from '../lib/params'
import { PageHeader } from '../components/PageHeader'
import { DashboardControls, DashboardFilters } from '../components/DashboardControls'
import { PendingStats } from '../components/PendingStats'
import { lazy, Suspense } from 'react'
import type { DataRow } from './modules/shared'
const AimModule = lazy(() => import('./modules/AimModule').then((m) => ({ default: m.AimModule })))
const DuelsModule = lazy(() => import('./modules/DuelsModule').then((m) => ({ default: m.DuelsModule })))
const UtilityModule = lazy(() => import('./modules/UtilityModule').then((m) => ({ default: m.UtilityModule })))
const ImpactModule = lazy(() => import('./modules/ImpactModule').then((m) => ({ default: m.ImpactModule })))
const MapsModule = lazy(() => import('./modules/MapsModule').then((m) => ({ default: m.MapsModule })))
const ProgressModule = lazy(() => import('./modules/ProgressModule').then((m) => ({ default: m.ProgressModule })))

interface ModuleBundle {
  player: string | null
  counts: { matches: number; rounds: number; duels: number; pending?: number }
  data: Record<string, unknown>
  summary?: DataRow | null
  trends: Record<string, DataRow[]>
  by_map: DataRow[]
  by_weapon: DataRow[]
  by_band: DataRow[]
  by_duel_type: DataRow[]
  matches: DataRow[]
  more: Record<string, unknown>
  players?: Record<string, string>
  filter_options?: {
    maps: string[]
    weapons: string[]
    weapon_icons?: Record<string, [string, number, number]>
    classes: string[]
    weapon_classes?: Record<string, string>
  }
  icons?: Record<string, string>
  benchmarks?: { metrics?: Record<string, { best: 'high' | 'low'; bands: [number, number, number] }> }
}

const config = {
  aim: { title: 'Aim', description: 'Accuracy, aim error, hit placement and shot discipline.' },
  duels: { title: 'Duels', description: 'Engagement outcomes, first-shot advantage and duel quality.' },
  utility: { title: 'Utility', description: 'Grenade usage, flash impact and utility efficiency.' },
  impact: { title: 'Impact', description: 'Opening duels, trades, clutches and round contribution.' },
  maps: { title: 'Maps', description: 'Performance breakdown by map.' },
  progress: { title: 'Progress', description: 'Match-by-match performance trends and milestones.' },
} as const

type ModuleId = keyof typeof config

// which filter groups each module actually uses: weapons/classes/duel_type are
// duel-level cuts, so they only show where the module draws duel data
const MODULE_FILTERS: Record<ModuleId, readonly string[]> = {
  aim: ['side', 'maps', 'weapons', 'duel_type'],
  duels: ['side', 'maps', 'weapons', 'duel_type'],
  utility: ['side', 'maps'],
  impact: ['side', 'maps', 'weapons', 'duel_type'],
  maps: ['side', 'maps'],
  progress: ['side', 'maps'],
}

export function DashboardModulePage({ module }: { module: ModuleId }) {
  const [params] = useSearchParams()
  const { t, language } = useTranslations()
  const filterKey = dashboardFilterKey(params)
  const period = params.get('period') ?? 'last_n'
  const query = useDashboardBundle<ModuleBundle>(filterKey, language, module)
  const current = config[module]
  const title = t(`nav_${module === 'aim' ? 'shooting' : module}`, current.title)
  const bundle = query.data
  const summary = bundle?.summary
  const lastN = Number(params.get('last_n') ?? 10)
  const periodLabel =
    period === 'dates'
      ? [params.get('date_from'), params.get('date_to')].filter(Boolean).join(' – ') || t('mflt_range', 'Dates')
      : period === 'all'
        ? t('dash_all_matches', 'All matches')
        : period === 'last_n' && Number.isFinite(lastN)
          ? `${lastN} ${t('dash_matches_n', 'matches')}`
          : t('dash_all_matches', 'All matches')

  return (
    <>
      <PageHeader title={title} description={t(`${module}_caption`, current.description)} trailing={<DashboardControls bundle={query.data} />} />
      <DashboardFilters bundle={query.data} groups={MODULE_FILTERS[module]} />
      {query.isLoading && <div className="state-panel">{t('loading_dashboard', 'Loading dashboard data…')}</div>}
      {query.error && <div className="state-panel state-error">{query.error.message}</div>}
      {bundle && <PendingStats pending={bundle.counts?.pending ?? 0} filterKey={filterKey} />}
      {bundle && !bundle.player && (
        <div className="state-panel">
          {t('dash_no_player', 'No player selected. Analyze a demo or configure a Steam account to populate the dashboard.')}
        </div>
      )}
      {bundle && summary && (
        <>
          <div className="module-context">
            <span>
              <b>{bundle.counts.matches}</b> {t('module_matches', 'matches')}
            </span>
            <span>
              <b>{bundle.counts.rounds}</b> {t('module_rounds', 'rounds')}
            </span>
            <span>
              <b>{bundle.counts.duels}</b> {t('module_duels', 'duels')}
            </span>
            <span>
              {t('period_label', 'Period')}: <b>{periodLabel}</b>
            </span>
          </div>
          <Suspense fallback={<div className="state-panel">{t('loading_dashboard', 'Loading dashboard data…')}</div>}>
            <div className={`module-grid module-${module}`}>
              {module === 'aim' && <AimModule data={bundle.data} trends={bundle.trends ?? {}} summary={summary} duels={bundle.counts.duels} />}
              {module === 'duels' && <DuelsModule data={bundle.data} byBand={bundle.by_band} byType={bundle.by_duel_type} />}
              {module === 'utility' && <UtilityModule data={bundle.data} icons={bundle.icons} />}
              {module === 'impact' && <ImpactModule data={bundle.data} />}
            </div>
            {module === 'maps' && (
              <MapsModule
                rows={bundle.by_map}
                matches={(bundle.matches ?? []) as never}
                ratingBands={bundle.benchmarks?.metrics?.rating?.bands}
                winRateBands={bundle.benchmarks?.metrics?.win_rate?.bands}
              />
            )}
            {module === 'progress' && (
              <ProgressModule
                summary={summary}
                trends={bundle.trends ?? {}}
                matches={bundle.matches}
                more={bundle.more}
                ratingBands={bundle.benchmarks?.metrics?.rating?.bands}
              />
            )}
          </Suspense>
        </>
      )}
      {bundle && !summary && (
        <div className="state-panel">
          {t('dash_no_aggregates', 'No dashboard aggregates are available yet. Analyze one or more local demos first.')}
        </div>
      )}
    </>
  )
}
