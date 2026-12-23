import { Link, useSearchParams } from 'react-router-dom'
import { DashboardControls } from '../components/DashboardControls'
import { PageHeader } from '../components/PageHeader'
import { PendingStats } from '../components/PendingStats'
import { useDashboardBundle } from '../lib/dashboard'
import { useTranslations, type Translate } from '../lib/i18n'
import { dashboardFilterKey } from '../lib/params'
import { MapList, Rings, WeaponList } from './dashboard/Breakdowns'
import { type DashboardData, type Summary } from './dashboard/model'
import { ProfileRadar } from './dashboard/ProfileRadar'
import { StatGrid } from './dashboard/StatGrid'
import { TrendPanel } from './dashboard/TrendPanel'

export function DashboardPage() {
  const [params] = useSearchParams()
  const filterKey = dashboardFilterKey(params)
  const { t, language } = useTranslations()
  const query = useDashboardBundle<DashboardData>(filterKey, language, 'overview')
  const summary = query.data?.summary

  return (
    <>
      <PageHeader
        title={t('dash_title', 'Dashboard')}
        description={t('dash_caption', 'Match history and performance overview')}
        trailing={<DashboardControls bundle={query.data} />}
      />
      {query.isLoading && <div className="state-panel">{t('loading_dashboard', 'Loading dashboard data…')}</div>}
      {query.error && <div className="state-panel state-error">{query.error.message}</div>}
      {query.data && <PendingStats pending={query.data.counts?.pending ?? 0} filterKey={filterKey} />}
      {query.data && !summary && (
        <div className="state-panel">
          {t('dash_no_aggregates', 'No dashboard aggregates are available yet. Analyze one or more local demos first.')}
        </div>
      )}
      {query.data && summary && (
        <>
          {!query.data.player && (
            <div className="state-panel">
              {t('dash_no_player', 'No player selected. Analyze a demo or configure a Steam account to populate the dashboard.')}
            </div>
          )}
          <div className="dash-hero">
            <ProfileRadar current={query.data.data?.radar?.cur} previous={query.data.data?.radar?.prev} t={t} />
            <TrendPanel filterKey={filterKey} t={t} />
          </div>
          <StatGrid data={query.data} summary={summary} t={t} language={language} />
          <div className="dash-columns">
            <Rings summary={summary} t={t} />
            <MapList data={query.data} search={params.size ? `?${params}` : ''} t={t} />
            <WeaponList data={query.data} t={t} />
          </div>
          <p className="dash-takeaway">
            <b>{t('dash_reading_title', 'Period takeaway')}:</b> {dashboardReading(summary, t)}
          </p>
          <InsightSection data={query.data} params={params} t={t} />
        </>
      )}
    </>
  )
}

type SectionProps = { data: DashboardData; t: Translate }

function InsightSection({ data, params, t }: SectionProps & { params: URLSearchParams }) {
  return (
    <section className="content-section insight-section">
      <div className="section-heading">
        <div>
          <span className="eyebrow">{t('dash_insight_label', 'MATCH REVIEW')}</span>
          <h2>{t('dash_focus_title', 'What to train')}</h2>
          <p>{t('dash_insight_caption', 'A short evidence-led plan from the selected matches.')}</p>
        </div>
      </div>
      {data.localized?.focus && (
        <article className="focus-card focus-feature">
          <div className="focus-symbol" aria-hidden="true">
            <svg viewBox="0 0 48 48">
              <circle cx="24" cy="24" r="15" />
              <circle cx="24" cy="24" r="5" />
              <path d="M24 2v10m0 24v10M2 24h10m24 0h10" />
            </svg>
          </div>
          <div className="focus-copy">
            <span>{t('dc_focus_of_week', 'Focus of the week')}</span>
            <p>{data.localized.focus.text}</p>
            <small>
              {t('dash_train', 'Train:')} {data.localized.focus.hint_text}
            </small>
          </div>
          {insightPath(data.localized.focus.chart, params) && (
            <Link className="ui-button ui-button--secondary ui-button--sm focus-cta" to={insightPath(data.localized.focus.chart, params)!}>
              {t('dash_show_chart', 'Open analysis')} <b aria-hidden="true">↗</b>
            </Link>
          )}
        </article>
      )}
      <div className="insight-grid">
        {(data.localized?.insights ?? []).map((insight, index) => (
          <article className={`insight-card ${insight.low ? 'low' : ''}`} key={`${insight.kind}-${index}`}>
            <div className="insight-topline">
              <span className="insight-index">{String(index + 1).padStart(2, '0')}</span>
              <span className="insight-category">{insight.low ? t('dash_sample_note', 'LOW SAMPLE') : t('dash_key_finding', 'KEY FINDING')}</span>
            </div>
            <p>{insight.text}</p>
            <div className="insight-footer">
              <small>
                {insight.low ? (
                  insight.low_n_text
                ) : (
                  <>
                    {insight.sample_n ? <b>n={insight.sample_n}</b> : null}
                    {insight.hint_text ? ` · ${insight.hint_text}` : ''}
                  </>
                )}
              </small>
              {!insight.low && insightPath(insight.chart, params) && (
                <Link to={insightPath(insight.chart, params)!}>
                  {t('dash_show_chart', 'Open analysis')} <span aria-hidden="true">→</span>
                </Link>
              )}
            </div>
          </article>
        ))}
      </div>
      {!data.localized?.focus && !data.localized?.insights.length && (
        <div className="empty-state">{t('dash_ins_none', 'Not enough data for training insights yet.')}</div>
      )}
    </section>
  )
}

function dashboardReading(summary: Summary, t: (key: string, fallback: string) => string): string {
  const deltas = summary.delta ?? {}
  const current = summary.cur ?? {}
  const candidates = [
    { id: 'rating', label: t('dash_rating', 'Rating'), value: deltas.rating, now: current.rating },
    { id: 'kd', label: t('m_kd', 'K/D'), value: deltas.kd, now: current.kd },
    { id: 'adr', label: t('col_adr', 'ADR'), value: deltas.adr, now: current.adr },
    { id: 'kast', label: t('dash_kast', 'KAST'), value: deltas.kast, now: current.kast },
    { id: 'win_rate', label: t('dash_win_rate', 'Win rate'), value: deltas.win_rate, now: current.win_rate },
  ]
    .filter(
      (item): item is typeof item & { value: number; now: number } =>
        typeof item.value === 'number' &&
        Number.isFinite(item.value) &&
        typeof item.now === 'number' &&
        Number.isFinite(item.now) &&
        Math.abs(item.now - item.value) > 1e-9,
    )
    .map((item) => ({ ...item, relative: Math.abs(item.value / (item.now - item.value)) }))
  if (!candidates.length) return t('dash_reading_empty', 'Not enough previous-period data to explain a change yet.')
  const strongest = [...candidates].sort((a, b) => b.relative - a.relative)[0]
  const direction =
    strongest.value > 0 ? t('dash_improved', 'improved') : strongest.value < 0 ? t('dash_dipped', 'dipped') : t('dash_steady', 'stayed level')
  const places = strongest.id === 'rating' || strongest.id === 'kd' ? 2 : 0
  const amount = `${strongest.value > 0 ? '+' : ''}${strongest.value.toFixed(places)}`
  const relative = `${(strongest.relative * 100).toFixed(0)}%`
  return t(
    'dash_reading_body',
    '{metric} {direction} most against the previous period: {amount} ({relative} relative change). Check the training notes below for likely causes.',
  )
    .replace('{metric}', strongest.label)
    .replace('{direction}', direction)
    .replace('{amount}', amount)
    .replace('{relative}', relative)
}

function insightPath(chart?: [string | null, string | null], params?: URLSearchParams): string | null {
  if (!chart?.[0]) return null
  const tab = chart[0] === 'shooting' ? 'aim' : chart[0]
  if (!['aim', 'duels', 'utility', 'impact', 'maps', 'progress'].includes(tab)) return null
  const search = params?.toString()
  return `/${tab}${search ? `?${search}` : ''}`
}
