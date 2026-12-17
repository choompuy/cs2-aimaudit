import { useNavigate, useSearchParams } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { api } from '../lib/api'
import { enumLabel, finite, fmtMetric, metricLabel, prettyMap } from '../lib/cells'
import { fmtDeg, fmtMoney, fmtPct, fmtRatio, fmtSeconds } from '../lib/fmt'
import { useTranslations, type Translate } from '../lib/i18n'
import { dashboardFilterKey } from '../lib/params'
import { PageHeader } from '../components/PageHeader'
import { DashboardControls } from '../components/DashboardControls'
import { PendingStats } from '../components/PendingStats'
import { RowsTable } from '../components/RowsTable'
import type { SparkPoint } from '../components/Sparkline'
import { MetricTrendCard } from '../components/MetricTrendCard'
import { TrendChart } from '../components/charts'
import { HitDistribution } from '../components/HitDistribution'
import { ScoreBreakdown } from '../components/ScoreBreakdown'
import { MapCard } from '../components/MapCard'
import { gradeMetric, type GradeLevel } from '../lib/grading'
import { Columns, FormStrip, Meters, Mirror, Panel, StatTiles, tier, type MeterItem, type StatItem } from '../components/viz'

type DataRow = Record<string, unknown>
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
  unsupported_filters?: string[]
  filter_options?: { maps: string[]; weapons: string[]; weapon_icons?: Record<string, [string, number, number]>; classes: string[] }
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

export function DashboardModulePage({ module }: { module: ModuleId }) {
  const [params] = useSearchParams()
  const { t, language } = useTranslations()
  const filterKey = dashboardFilterKey(params)
  const period = params.get('period') ?? 'last_n'
  const query = useQuery({
    queryKey: ['dashboard', 'bundle', filterKey, language],
    queryFn: () => api<ModuleBundle>(`/api/dashboard/bundle?${filterKey}&lang=${language}`),
  })
  const current = config[module]
  const title = t(`nav_${module === 'aim' ? 'shooting' : module}`, current.title)
  const bundle = query.data
  const summary = bundle?.summary
  const lastN = Number(params.get('last_n') ?? 10)
  const periodLabel =
    period === 'all'
      ? t('dash_all_matches', 'All matches')
      : period === 'last_n' && Number.isFinite(lastN)
        ? `${lastN} ${t('dash_matches_n', 'matches')}`
        : t('dash_all_matches', 'All matches')

  return (
    <>
      <PageHeader
        title={title}
        description={t(`${module}_caption`, current.description)}
        trailing={
          <DashboardControls
            players={bundle?.players}
            selectedPlayer={bundle?.player ?? ''}
            maps={bundle?.filter_options?.maps ?? []}
            weapons={bundle?.filter_options?.weapons ?? []}
            weaponIcons={bundle?.filter_options?.weapon_icons}
            classes={bundle?.filter_options?.classes ?? []}
          />
        }
      />
      {query.isLoading && <div className="state-panel">{t('loading_dashboard', 'Loading dashboard data…')}</div>}
      {query.error && <div className="state-panel state-error">{query.error.message}</div>}
      {bundle && <PendingStats pending={bundle.counts?.pending ?? 0} filterKey={filterKey} />}
      {bundle?.unsupported_filters?.includes('exclude_multi_target') && (
        <div className="filter-note">
          {t(
            'filter_multi_target_unsupported',
            'Multi-target duel exclusion is not supported by the current cached duel schema; it has not been applied.',
          )}
        </div>
      )}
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
          {module === 'aim' && <AimModule data={bundle.data} trends={bundle.trends ?? {}} summary={summary} duels={bundle.counts.duels} />}
          {module === 'duels' && <DuelsModule data={bundle.data} byBand={bundle.by_band} byType={bundle.by_duel_type} />}
          {module === 'utility' && <UtilityModule data={bundle.data} />}
          {module === 'impact' && <ImpactModule data={bundle.data} />}
          {module === 'maps' && (
            <MapsModule
              rows={bundle.by_map}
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

/* ------------------------------------------------------------------ aim */

const ERR_ORDER = ['e1', 'e13', 'e36', 'e6']
const SPEED_EDGES = [0, 50, 80, 150, 250]

function AimModule({ data, trends, summary, duels }: { data: DataRow; trends: Record<string, DataRow[]>; summary: DataRow; duels: number }) {
  const { t } = useTranslations()
  const empty = t('no_data', 'No data for the selected filters.')
  const cond = obj(data.cond)
  const byErr = rows(cond.by_err).sort((a, b) => ERR_ORDER.indexOf(String(a.bin)) - ERR_ORDER.indexOf(String(b.bin)))
  const ladder = rows(data.ladder)
  const ladderMax = Math.max(0, ...ladder.map((r) => num(r.shots) ?? 0))
  const speed = rows(data.speed_acc).filter((r) => (num(r.n) ?? 0) > 0)
  const bias = obj(data.bias)
  const risky = obj(data.risky_val)
  const [riskyN, riskyAcc] = pair(risky.risky)
  const [safeN, safeAcc] = pair(risky.safe)
  const scores = obj(data.scores)
  const hitgroups = rows(data.hitgroups)
    .map((row) => ({ zone: String(row.zone), hits: num(row.hits) ?? 0, damage: num(row.dmg) ?? 0, share: num(row.share) ?? 0 }))
    .sort((a, b) => b.hits - a.hits)
  const errLow = byErr.filter((r) => ['e1', 'e13'].includes(String(r.bin)))
  const errHigh = byErr.find((r) => r.bin === 'e6')
  const lowErrWr = weightedRate(errLow, 'wr')
  const errGap = lowErrWr != null && num(errHigh?.wr) != null ? lowErrWr - (num(errHigh?.wr) ?? 0) : null
  return (
    <>
      <AimHero
        score={num(scores.aim)}
        firstAcc={num(obj(summary.cur).first_acc)}
        aimErr={num(obj(summary.cur).aim_err)}
        accuracy={num(obj(summary.cur).accuracy)}
        headShare={num(hitgroups.find((r) => r.zone === 'head')?.share)}
        speed={speed}
        duels={duels}
        t={t}
      />
      <ScoreBreakdown
        title={t('dc_score_aim', 'Aim score')}
        score={num(scores.aim)}
        parts={rows(scores.aim_parts)
          .map((part) => ({ part: String(part.part), value: num(part.value) ?? 0, weight: num(part.weight) ?? 0 }))
          .filter((part) => part.weight > 0)}
        t={t}
        emptyLabel={empty}
      />
      <div className="panel-grid aim-analysis-grid">
        <Panel title={t('dc_wr_by_err', 'Win rate vs aim error')} aside={t('dc_err_units', 'First-shot aim error · degrees')}>
          <Meters
            empty={empty}
            max={100}
            items={byErr.map((r) => ({
              key: String(r.bin),
              label: enumLabel('bin', String(r.bin), t),
              value: num(r.wr),
              text: fmtPct(num(r.wr), 0),
              sub: `${r.wins ?? 0}/${r.n ?? 0} ${t('duel_count', 'duels').toLowerCase()}`,
              tone: tier(num(r.wr), 55, 45),
            }))}
          />
          <p className="aim-panel-note">
            {t(
              'aim_error_reading',
              'Each bar groups duels by first-shot crosshair error; bar length is duel win rate. The count is the sample size.',
            )}
          </p>
          {errGap != null && (
            <p className="aim-insight-line">
              <b>{fmtPct(lowErrWr, 0)}</b> {t('aim_err_under', 'win rate at ≤3° vs')} <b>{fmtPct(num(errHigh?.wr), 0)}</b>{' '}
              {t('aim_err_over', 'above 6°')} · {t('aim_gap_points', 'a {n}-point difference').replace('{n}', Math.abs(errGap).toFixed(0))}
            </p>
          )}
        </Panel>
        <Panel
          className="aim-hit-placement"
          title={t('aim_hit_placement', 'Where shots connect')}
          aside={t('aim_hit_panel_aside', 'Hits · damage · share')}
        >
          <HitDistribution groups={hitgroups} t={t} />
        </Panel>
      </div>
      <Panel
        className="panel-wide aim-ladder-panel"
        title={t('dc_ladder', 'How accuracy changes through a spray')}
        aside={t('dc_bullet_n', 'bullet number in the series')}
      >
        <Columns
          empty={empty}
          items={ladder.map((r) => {
            const shots = num(r.shots) ?? 0
            return {
              key: String(r.idx),
              label: String(r.idx),
              value: num(r.acc),
              text: fmtPct(num(r.acc), 0),
              title: `#${r.idx}: ${fmtPct(num(r.acc), 1)} · ${shots} ${t('dc_shots_n', 'shots')}`,
              tone: r.idx === 1 ? ('accent' as const) : ('info' as const),
              muted: shots < ladderMax * 0.08,
            }
          })}
        />
        <p className="aim-panel-note">
          {t(
            'aim_ladder_note',
            'The x-axis is shot number within a burst; bar height and label show hit accuracy. Hover a bar to see the number of shots. Dim bars have smaller samples.',
          )}
        </p>
      </Panel>
      <div className="panel-grid aim-control-grid">
        <Panel title={t('dc_acc_by_speed', 'First-shot accuracy by movement speed')} aside="u/s">
          <Meters
            empty={empty}
            max={100}
            items={speed.map((r) => {
              const lo = num(r.lo) ?? 0
              const hi = SPEED_EDGES[SPEED_EDGES.indexOf(lo) + 1]
              return {
                key: String(r.bin),
                label: hi == null ? `${lo}+` : `${lo}–${hi}`,
                value: num(r.acc),
                text: fmtPct(num(r.acc), 0),
                sub: `${r.n ?? 0} ${t('dc_shots_n', 'shots')}`,
                tone: tier(num(r.acc), 30, 12),
              }
            })}
          />
          <p className="aim-panel-note">
            {t(
              'aim_speed_note',
              'First shots only. Speed is measured at the shot in game units per second; each row includes the sample size. Under 80 u/s is the near-stationary range.',
            )}
          </p>
        </Panel>
        <Panel title={t('aim_discipline_title', 'Control and shot discipline')} aside={t('accuracy', 'Shot accuracy')}>
          <div className="aim-discipline-group">
            <div className="aim-subhead">
              <strong>{t('dc_wr_of_duels', 'Duel win rate')}</strong>
              <span>{t('aim_discipline_win_explainer', 'Outcomes split by movement state')}</span>
            </div>
            <div className="aim-discipline-compare">
              <DisciplineBar label={t('dc_wr_standing', 'Standing / slow')} value={standItem('stand', '', cond.standing, t)} />
              <DisciplineBar label={t('dc_wr_moving', 'Moving')} value={standItem('move', '', cond.moving, t)} />
            </div>
          </div>
          <div className="aim-risk-group">
            <div className="aim-subhead">
              <strong>{t('accuracy', 'Shot accuracy')}</strong>
              <span>{t('aim_risky_explainer', 'Shots marked risky by the distance and speed model')}</span>
            </div>
            <div className="aim-risk-row">
              <div>
                <span>{t('dc_risky_val', 'Risky shots')}</span>
                <strong className="negative-text">{fmtPct(riskyAcc, 0)}</strong>
                <small>
                  {riskyN ?? 0} {t('dc_shots_n', 'shots')}
                </small>
              </div>
              <div>
                <span>{t('dc_without', 'Without the flag')}</span>
                <strong className="positive-text">{fmtPct(safeAcc, 0)}</strong>
                <small>
                  {safeN ?? 0} {t('dc_shots_n', 'shots')}
                </small>
              </div>
            </div>
          </div>
        </Panel>
      </div>
      <Panel
        className="panel-wide aim-bias-panel"
        title={t('dc_bias_card', 'Crosshair correction pattern')}
        aside={`${t('dc_bias_sample', 'shots analyzed')}: ${bias.n ?? 0}`}
      >
        <p className="aim-panel-note">
          {t(
            'aim_bias_explainer',
            'The center means no typical correction. The dot marks the median adjustment; the shaded field is scaled by the middle half of observed corrections.',
          )}
        </p>
        <AimBias bias={bias} t={t} />
      </Panel>
      <section className="aim-trend-section">
        <SectionTitle title={t('aim_history_title', 'Aim over time')} />
        <p className="aim-panel-note aim-trend-note">
          {t('aim_trend_explainer', 'Each point is one match. Open a graph to inspect match values and comparisons.')}
        </p>
        <TrendSection
          values={summary.cur}
          className="trend-grid aim-trend-grid"
          trends={trends}
          metrics={['aim_err', 'first_acc', 'accuracy', 'onhead', 'cs_pct']}
          deltas={obj(summary.delta)}
          sparkline
          descriptions={{
            aim_err: t('aim_trend_aim_err', 'Median angle between the crosshair and the enemy head at the first duel shot. Lower is better.'),
            first_acc: t('aim_trend_first_acc', 'First-shot hits divided by analyzed first shots in duels.'),
            accuracy: t('aim_trend_accuracy', 'All hits divided by bullets fired, including spray follow-up shots.'),
            onhead: t('aim_trend_onhead', 'Share of duels where the crosshair was inside the head hitbox at the first shot.'),
            cs_pct: t('aim_trend_cs_pct', 'Share of measured shots fired at 80 game units per second or slower.'),
          }}
        />
      </section>
    </>
  )
}

function AimHero({
  score,
  firstAcc,
  aimErr,
  accuracy,
  headShare,
  speed,
  duels,
  t,
}: {
  score: number | null
  firstAcc: number | null
  aimErr: number | null
  accuracy: number | null
  headShare: number | null
  speed: DataRow[]
  duels: number
  t: Translate
}) {
  const sorted = [...speed].sort((a, b) => (num(a.lo) ?? 0) - (num(b.lo) ?? 0))
  const slow = sorted[0]
  const fast = sorted.findLast((row) => (num(row.n) ?? 0) > 0)
  const slowAcc = num(slow?.acc)
  const fastAcc = num(fast?.acc)
  const gap = slowAcc != null && fastAcc != null ? slowAcc - fastAcc : null
  const insightKey = gap == null ? 'aim_sample_reading' : gap >= 0 ? 'aim_speed_gap_down' : 'aim_speed_gap_up'
  const insightFallback =
    gap == null
      ? 'Review first-shot error and hit placement below to identify the strongest aim signal in this sample.'
      : gap >= 0
        ? 'First-shot accuracy drops {gap} points as movement speed rises.'
        : 'First-shot accuracy rises {gap} points in the faster movement band.'
  const insight = t(insightKey, insightFallback).replace('{gap}', Math.abs(gap ?? 0).toFixed(0))
  const scoreVal = Math.max(0, Math.min(100, score ?? 0))
  return (
    <section className="aim-hero">
      <div className="aim-hero-rating">
        <span className="eyebrow">{t('aim_score', 'AIM SCORE')}</span>
        <div className="aim-score-ring" style={{ '--score': scoreVal } as React.CSSProperties}>
          <strong>{score == null ? '—' : Math.round(scoreVal)}</strong>
        </div>
        <small>{t('aim_score_caption', 'A combined view of precision and shot control')}</small>
      </div>
      <div className="aim-hero-story">
        <span className="eyebrow">{t('aim_data_reading', 'WHAT THE SAMPLE SHOWS')}</span>
        <h2>{insight}</h2>
        <p>
          {slow && fast
            ? `${fmtPct(slowAcc, 0)} ${t('aim_speed_at', 'at')} ${speedLabel(slow)} u/s · ${fmtPct(fastAcc, 0)} ${t('aim_speed_at', 'at')} ${speedLabel(fast)} u/s · ${slow.n ?? 0} / ${fast.n ?? 0} ${t('dc_shots_n', 'shots')}`
            : t('aim_data_reading_hint', 'Use the charts below to compare aim quality across shots and situations.')}
        </p>
        <div className="aim-hero-range">
          <div>
            <i style={{ width: `${Math.max(0, Math.min(100, slowAcc ?? 0))}%` }} />
          </div>
          <div>
            <i style={{ width: `${Math.max(0, Math.min(100, fastAcc ?? 0))}%` }} />
          </div>
        </div>
        <div className="aim-range-labels">
          <span>{t('aim_slow', 'Low movement')}</span>
          <span>{t('aim_fast', 'High movement')}</span>
        </div>
      </div>
      <div className="aim-hero-stats">
        <AimMetric label={t('col_first_acc', 'First-shot accuracy')} value={fmtPct(firstAcc, 1)} sample={`${duels} ${t('duel_count', 'duels')}`} />
        <AimMetric label={t('median_error', 'Median aim error')} value={fmtDeg(aimErr, 2)} />
        <AimMetric label={t('aim_hit_accuracy', 'Overall accuracy')} value={fmtPct(accuracy, 1)} />
        <AimMetric label={t('aim_head_share', 'Head hit share')} value={fmtPct(headShare, 1)} />
      </div>
    </section>
  )
}

function speedLabel(row: DataRow) {
  const lo = num(row.lo) ?? 0
  const hi = SPEED_EDGES[SPEED_EDGES.indexOf(lo) + 1]
  return hi == null ? `${lo}+` : `${lo}–${hi}`
}

function AimMetric({ label, value, sample }: { label: string; value: string; sample?: string }) {
  return (
    <div className="aim-hero-metric">
      <span>{label}</span>
      <strong>{value}</strong>
      {sample && <small>{sample}</small>}
    </div>
  )
}

function DisciplineBar({ label, value }: { label: string; value: StatItem }) {
  const pct = Number.parseFloat(value.value)
  return (
    <div className="discipline-bar">
      <div>
        <span>{label}</span>
        <strong>{value.value}</strong>
        <small>{value.sub}</small>
      </div>
      <i>
        <b style={{ width: `${Number.isFinite(pct) ? Math.max(0, Math.min(100, pct)) : 0}%` }} />
      </i>
    </div>
  )
}

function AimBias({ bias, t }: { bias: DataRow; t: Translate }) {
  const yaw = num(bias.dy_med) ?? 0
  const pitch = num(bias.dp_med) ?? 0
  const yawSpread = Math.max(1, num(bias.dy_iqr) ?? 1)
  const pitchSpread = Math.max(1, num(bias.dp_iqr) ?? 1)
  const locate = (dy: number, dp: number) => ({
    x: 220 + Math.max(-2, Math.min(2, dy / yawSpread)) * 80,
    y: 86 - Math.max(-1.2, Math.min(1.2, dp / pitchSpread)) * 52,
  })
  const median = locate(yaw, pitch)
  const samples = rows(bias.points)
    .map((point) => ({ dy: num(point.dy), dp: num(point.dp) }))
    .filter((point): point is { dy: number; dp: number } => point.dy != null && point.dp != null)
  return (
    <div className="aim-bias-visual">
      <svg
        viewBox="0 0 440 172"
        role="img"
        aria-label={`${t('dc_bias_yaw', 'Yaw bias')}: ${fmtDeg(yaw, 2)}, ${t('dc_bias_pitch', 'Pitch bias')}: ${fmtDeg(pitch, 2)}`}
      >
        <rect x="20" y="12" width="400" height="146" rx="8" className="aim-bias-field" />
        <path d="M220 22v126M30 86h380" className="aim-bias-axis" />
        <circle cx="220" cy="86" r="5" className="aim-bias-center" />
        <g aria-label={t('aim_bias_all_points', 'All measured first-shot corrections')} className="aim-bias-cloud">
          {samples.map((point, index) => {
            const at = locate(point.dy, point.dp)
            return <circle key={index} cx={at.x} cy={at.y} r="2.2" />
          })}
        </g>
        <path d={`M220 86L${median.x} ${median.y}`} className="aim-bias-vector" />
        <circle cx={median.x} cy={median.y} r="7" className="aim-bias-dot">
          <title>{t('aim_bias_median_point', 'Median correction')}</title>
        </circle>
        <text x="30" y="151">
          {t('dc_right', 'Right')}
        </text>
        <text x="414" y="151" textAnchor="end">
          {t('dc_left', 'Left')}
        </text>
        <text x="228" y="26">
          {t('dc_up', 'Up')}
        </text>
        <text x="228" y="145">
          {t('dc_down', 'Down')}
        </text>
      </svg>
      <div className="aim-bias-summary">
        <div className="aim-bias-legend">
          <span>
            <i className="sample-dot" />
            {t('aim_bias_all_points', 'Every first shot')}
          </span>
          <span>
            <i className="median-dot" />
            {t('aim_bias_median_point', 'Median correction')}
          </span>
        </div>
        <div className="aim-bias-readings">
          <AimMetric
            label={t('dc_bias_yaw', 'Median yaw correction')}
            value={fmtDeg(yaw, 2)}
            sample={yaw >= 0 ? t('dc_left', 'Left') : t('dc_right', 'Right')}
          />
          <AimMetric
            label={t('dc_bias_pitch', 'Median pitch correction')}
            value={fmtDeg(pitch, 2)}
            sample={pitch >= 0 ? t('dc_up', 'Up') : t('dc_down', 'Down')}
          />
          <AimMetric
            label={t('dc_bias_spread', 'Typical correction spread')}
            value={`${fmtDeg(num(bias.dy_iqr), 2)} / ${fmtDeg(num(bias.dp_iqr), 2)}`}
            sample={t('dc_bias_yaw_pitch', 'yaw / pitch IQR')}
          />
        </div>
      </div>
    </div>
  )
}

/* ------------------------------------------------------------------ duels */

function DuelsModule({ data, byBand, byType }: { data: DataRow; byBand: DataRow[]; byType: DataRow[] }) {
  const { t } = useTranslations()
  const empty = t('no_data', 'No data for the selected filters.')
  const cond = obj(data.cond)
  const first = rows(cond.by_first)
  const mine = first.find((r) => r.case === 'me')
  const theirs = first.find((r) => r.case === 'opp')
  const total = first.reduce((sum, r) => sum + (num(r.n) ?? 0), 0)
  const wins = first.reduce((sum, r) => sum + (num(r.wins) ?? 0), 0)
  return (
    <>
      <StatTiles
        items={[
          { key: 'n', label: t('module_duels', 'duels'), value: String(total), sub: `${wins} ${t('wins', 'Wins').toLowerCase()}` },
          {
            key: 'wr',
            label: t('dc_wr_of_duels', 'Duel win rate'),
            value: fmtPct(total ? (wins / total) * 100 : null, 0),
            tone: tier(total ? (wins / total) * 100 : null, 55, 45),
          },
          {
            key: 'me',
            label: `${t('first_shooter', 'First shooter')}: ${t('first_me', 'me')}`,
            value: fmtPct(num(mine?.wr), 0),
            sub: `${mine?.wins ?? 0}/${mine?.n ?? 0}`,
            tone: tier(num(mine?.wr), 55, 45),
          },
          {
            key: 'opp',
            label: `${t('first_shooter', 'First shooter')}: ${t('first_opponent', 'opponent')}`,
            value: fmtPct(num(theirs?.wr), 0),
            sub: `${theirs?.wins ?? 0}/${theirs?.n ?? 0}`,
            tone: tier(num(theirs?.wr), 55, 45),
          },
          {
            key: 'cls',
            label: t('dc_classified_share', 'classified: {v}').replace(': {v}', ''),
            value: fmtPct((num(data.classified) ?? 0) * 100, 0),
          },
        ]}
      />
      <div className="panel-grid">
        <Panel title={t('dc_wr_by_band', 'Win rate by distance')} aside={t('dc_wr_short', 'WR')}>
          <Meters
            empty={empty}
            max={100}
            items={rows(cond.by_band).map((r) => ({
              key: String(r.band),
              label: enumLabel('band', String(r.band), t),
              value: num(r.wr),
              text: fmtPct(num(r.wr), 0),
              sub: `${r.wins ?? 0}/${r.n ?? 0}`,
              tone: tier(num(r.wr), 55, 45),
            }))}
          />
        </Panel>
        <Panel title={t('dc_why_lose', 'Why I lose duels')} aside={t('dc_share_title', 'Share of lost duels, %')}>
          <Meters empty={empty} items={lossItems(data.loss, t)} />
        </Panel>
      </div>
      <section className="content-section">
        <SectionTitle title={t('duels_distance_bands', 'Duel distance bands')} />
        <RowsTable
          settingsKey="dashboard-duels-distance"
          rows={byBand}
          columns={[
            ['band', t('col_distance', 'Distance')],
            ['duels', t('duel_count', 'Duels')],
            ['kd', t('m_kd', 'K/D')],
            ['hs_pct', t('headshots', 'Headshots')],
            ['open_win_pct', t('opening_win_rate', 'Opening win rate')],
            ['err_med', t('median_error', 'Median error')],
            ['dur_med', t('median_duration', 'Median duration')],
          ]}
        />
      </section>
      <section className="content-section">
        <SectionTitle title={t('duels_types', 'Duel types')} />
        <RowsTable
          settingsKey="dashboard-duels-types"
          rows={byType}
          columns={[
            ['type', t('type', 'Type')],
            ['duels', t('duel_count', 'Duels')],
            ['kd', t('m_kd', 'K/D')],
            ['hs_pct', t('headshots', 'Headshots')],
            ['open_win_pct', t('opening_win_rate', 'Opening win rate')],
            ['traded', t('trades', 'Trades')],
          ]}
        />
      </section>
      <div className="panel-grid">
        <Panel title={t('dc_trade_funnel', 'Trade funnel')}>
          <Funnel value={data.funnel} t={t} />
        </Panel>
        <Panel title={t('dc_who_first', 'Who fired first')} aside={t('dc_wr_of_duels', 'Duel win rate')}>
          <Meters empty={empty} max={100} items={firstItems(cond.by_first, t)} />
        </Panel>
      </div>
    </>
  )
}

/* ------------------------------------------------------------------ utility */

const NADES: Array<[string, string, string]> = [
  ['flash', 'ut_kind_flash', 'Flashes'],
  ['smoke', 'ut_kind_smoke', 'Smokes'],
  ['he', 'ut_kind_he', 'HE'],
  ['molotov', 'ut_kind_molotov', 'Molotovs'],
  ['decoy', 'ut_kind_decoy', 'Decoys'],
]

function UtilityModule({ data }: { data: DataRow }) {
  const { t } = useTranslations()
  const empty = t('no_data', 'No data for the selected filters.')
  const util = obj(data.util)
  const scores = obj(data.scores)
  const thrown = num(util.thrown) ?? 0
  if (!thrown) return <div className="empty-state">{t('dc_util_none', 'The match caches carry no utility data.')}</div>
  return (
    <>
      <ScoreBreakdown
        title={t('dc_score_utility', 'Utility score')}
        score={num(scores.utility)}
        parts={[
          ...rows(scores.utility_parts).map((part) => ({
            part: String(part.part),
            value: num(part.value),
            weight:
              (num(part.weight) ?? 0) *
              (num(scores.utility_quality) != null && num(scores.utility_quantity) != null ? 0.6 : num(scores.utility_quality) != null ? 1 : 0),
          })),
          ...(num(scores.utility_quantity) != null
            ? [{ part: 'quantity', value: num(scores.utility_quantity)!, weight: num(scores.utility_quality) != null ? 0.4 : 1 }]
            : []),
        ].filter((part): part is { part: string; value: number; weight: number } => part.value != null && part.weight > 0)}
        t={t}
        emptyLabel={empty}
      />
      <StatTiles
        columns={4}
        items={[
          {
            key: 'thrown',
            label: t('dc_nade_count', 'How many grenades thrown'),
            value: String(thrown),
            sub: `${fmtRatio(num(util.per_round), 2)} ${t('dc_per_round', 'grenades per round')}`,
          },
          {
            key: 'ef',
            label: t('enemies_flashed', 'Enemies flashed'),
            value: String(util.enemies_flashed ?? '—'),
            sub: `${fmtRatio(num(util.per_flash), 2)} ${t('dc_part_per_flash', 'Enemies per flash').toLowerCase()}`,
            tone: tier(num(util.per_flash), 0.8, 0.4),
          },
          {
            key: 'blind',
            label: t('dc_part_per_enemy', 'Blind seconds per enemy'),
            value: fmtSeconds(num(util.per_enemy), 2),
            sub: `${fmtRatio(num(util.enemy_blind_s), 0)} s`,
          },
          { key: 'fa', label: t('dc_assist_share', 'Flash -> kill'), value: String(util.flash_assists ?? 0), sub: fmtPct(num(util.assist_share), 1) },
          {
            key: 'dmg',
            label: t('dc_util_damage', 'Grenade damage'),
            value: String(util.util_dmg ?? 0),
            sub: `HE ${util.he_dmg ?? 0} · 🔥 ${util.fire_dmg ?? 0}`,
          },
          {
            key: 'team',
            label: t('dc_part_team_flashed', 'Teammates blinded'),
            value: String(util.team_flashed ?? 0),
            sub: `${fmtRatio(num(util.team_blind_s), 0)} s`,
            tone: (num(util.team_flashed) ?? 0) > (num(util.enemies_flashed) ?? 0) ? 'negative' : null,
          },
          {
            key: 'unused',
            label: t('dc_unused_per_death', '$ utility per death'),
            value: fmtMoney(num(util.unused_per_death)),
            sub: `${util.deaths_held ?? 0} ${t('dc_deaths_n', 'deaths')}`,
            tone: tier(num(util.unused_per_death), 150, 300, true),
          },
          {
            key: 'q',
            label: t('dc_util_quality', 'Utility: quality'),
            value: fmtRatio(num(scores.utility_quality), 0),
            sub: `${t('dc_util_quantity', 'Utility: quantity')}: ${fmtRatio(num(scores.utility_quantity), 0)}`,
          },
        ]}
      />
      <div className="panel-grid">
        <Panel title={t('dc_share_of_throws', 'share of throws')} aside={`${thrown} ${t('dc_thrown_n', 'thrown')}`}>
          <Meters
            empty={empty}
            items={NADES.filter(([key]) => (num(util[key]) ?? 0) > 0).map(([key, label, fallback]) => ({
              key,
              label: t(label, fallback),
              value: num(util[key]),
              text: String(util[key]),
              sub: fmtPct(((num(util[key]) ?? 0) / thrown) * 100, 0),
              tone: 'info',
            }))}
          />
        </Panel>
      </div>
      <section className="content-section">
        <SectionTitle title={t('progress_match_history', 'Match history')} />
        <RowsTable
          settingsKey="dashboard-utility-history"
          rows={rows(util.matches)}
          columns={[
            ['date', t('date', 'Date')],
            ['map', t('col_mmap', 'Map')],
            ['per_round', t('dc_per_round', 'grenades per round')],
            ['per_flash', t('dc_part_per_flash', 'Enemies per flash')],
            ['enemy_blind_s', t('dc_part_per_enemy', 'Blind seconds per enemy')],
            ['team_flashed', t('dc_part_team_flashed', 'Teammates blinded')],
            ['unused_per_death', t('dc_unused_per_death', '$ utility per death')],
          ]}
        />
      </section>
    </>
  )
}

/* ------------------------------------------------------------------ impact */

function ImpactModule({ data }: { data: DataRow }) {
  const { t } = useTranslations()
  const empty = t('no_data', 'No data for the selected filters.')
  const scores = obj(data.scores)
  const kast = obj(data.kast)
  const iso = obj(data.iso)
  const timing = obj(data.timing)
  const rounds = num(kast.rounds) ?? 0
  const role = typeof data.role === 'string' ? data.role : null
  const bins = Array.isArray(timing.bins) ? (timing.bins as number[]) : []
  const impactParts = rows(scores.impact_parts).map((part) => ({ part: String(part.part), value: num(part.value), weight: num(part.weight) ?? 0 }))
  return (
    <>
      <div className="score-breakdown-grid">
        <ScoreBreakdown
          title={t('dc_score_impact', 'Impact score')}
          score={num(scores.impact)}
          parts={impactParts.filter((part): part is { part: string; value: number; weight: number } => part.value != null && part.weight > 0)}
          t={t}
          emptyLabel={empty}
        />
      </div>
      <div className="panel-grid">
        <Panel title={t('impact_kast', 'KAST components')} aside={`${rounds} ${t('dc_rounds_n', 'rounds')}`}>
          <Meters
            empty={empty}
            max={rounds || 1}
            items={(['k', 'a', 's', 't'] as const).map((key) => ({
              key,
              label: t(`dc_kast_${key}`, key.toUpperCase()),
              value: num(kast[key]),
              text: String(kast[key] ?? 0),
              sub: rounds ? fmtPct(((num(kast[key]) ?? 0) / rounds) * 100, 0) : undefined,
              tone: 'accent' as const,
            }))}
          />
        </Panel>
        <Panel title={t('dc_trade_funnel', 'Trade funnel')}>
          <Funnel value={data.funnel} t={t} />
        </Panel>
      </div>
      <Panel className="panel-wide" title={t('dc_isolation', 'Isolation at death')} aside={`n=${iso.n ?? 0}`}>
        <StatTiles
          items={[
            {
              key: 'med',
              label: t('median_distance', 'Median distance to a teammate'),
              value: `${fmtRatio(num(iso.med), 0)} u`,
              sub: `~${fmtRatio((num(iso.med) ?? 0) / 52.5, 0)} m`,
            },
            {
              key: 'zone',
              label: t('dc_fn_in_zone', 'In trade zone'),
              value: fmtPct(num(iso.in_zone_pct), 0),
              sub: `${iso.in_zone ?? 0}/${iso.n ?? 0}`,
            },
            {
              key: 'tz',
              label: `${t('dc_fn_avenged', 'Avenged')} · ${t('dc_fn_in_zone', 'In trade zone').toLowerCase()}`,
              value: fmtPct(num(iso.traded_in_zone), 0),
              tone: 'positive',
            },
            { key: 'ta', label: `${t('dc_fn_avenged', 'Avenged')} · solo`, value: fmtPct(num(iso.traded_alone), 0), tone: 'negative' },
            { key: 'near', label: `${t('opening_win_rate', 'Opening win rate')} · near`, value: fmtPct(num(iso.open_wr_near), 0) },
            { key: 'far', label: `${t('opening_win_rate', 'Opening win rate')} · solo`, value: fmtPct(num(iso.open_wr_far), 0) },
          ]}
        />
      </Panel>
      <div className="panel-grid">
        <Panel
          title={t('dc_timing', 'When I kill and die')}
          aside={t('dc_after_bomb', 'Deaths after the bomb plant: {v:.0f}% (n={n}).')
            .replace('{v:.0f}', fmtRatio(num(timing.after_bomb_pct), 0))
            .replace('{n}', String(timing.deaths_n ?? 0))}
        >
          {bins.length > 1 ? (
            <Mirror
              up={(timing.kills as number[]) ?? []}
              down={(timing.deaths as number[]) ?? []}
              labels={bins.slice(0, -1).map((b) => `${b}s`)}
              upName={t('col_kills', 'Kills')}
              downName={t('col_deaths', 'Deaths')}
            />
          ) : (
            <div className="panel-empty">{empty}</div>
          )}
        </Panel>
        {role && (
          <Panel title={t('dc_role', 'Role (auto)')}>
            <div className="role-card">
              <strong>{t(`dc_role_${role}`, role)}</strong>
              <p>{t(`dc_role_${role}_why`, '')}</p>
            </div>
          </Panel>
        )}
      </div>
    </>
  )
}

/* ------------------------------------------------------------------ maps */

function MapsModule({
  rows: mapRows,
  ratingBands,
  winRateBands,
}: {
  rows: DataRow[]
  ratingBands?: [number, number, number]
  winRateBands?: [number, number, number]
}) {
  const { t } = useTranslations()
  const rating = ratingBands ?? [1.4, 1.1, 0.9]
  const winRate = winRateBands ?? [60, 50, 40]
  const ratingThresholds = { excellent: rating[0], good: rating[1], bad: rating[2] }
  const winRateThresholds = { good: winRate[1], bad: winRate[2] }
  const labels = {
    excellent: t('grade_excellent', 'Excellent'),
    good: t('grade_good', 'Good'),
    normal: t('grade_normal', 'Average'),
    poor: t('grade_poor', 'Needs work'),
    rating: t('col_rating', 'Rating'),
    winRate: t('win_rate', 'Win rate'),
    kd: t('m_kd', 'K/D'),
    adr: t('col_adr', 'ADR'),
    sides: t('map_side_win_rate', 'CT / T win rate'),
  }
  const best = [...mapRows].filter((r) => (num(r.n) ?? 0) > 0).sort((a, b) => (num(b.rating) ?? -Infinity) - (num(a.rating) ?? -Infinity))
  return (
    <>
      <div className="map-cards">
        {best.map((r) => (
          <MapCard
            key={String(r.map)}
            map={String(r.map)}
            matches={num(r.n) ?? 0}
            rating={num(r.rating)}
            winRate={num(r.win_rate)}
            kd={num(r.kd)}
            adr={num(r.adr)}
            ctWin={num(r.ct_round_win)}
            tWin={num(r.t_round_win)}
            ratingThresholds={ratingThresholds}
            winRateThresholds={winRateThresholds}
            labels={labels}
            sampleLabel={t('map_small_sample', 'Small sample · interpret carefully')}
            matchesLabel={t('module_matches', 'matches')}
          />
        ))}
      </div>
      <section className="content-section">
        <SectionTitle title={t('maps_performance', 'Map performance')} />
        <RowsTable
          settingsKey="dashboard-map-performance"
          rows={mapRows}
          ratingBands={ratingBands}
          columns={[
            ['map', t('col_mmap', 'Map')],
            ['n', t('module_matches', 'Matches')],
            ['rating', t('col_rating', 'Rating')],
            ['win_rate', t('win_rate', 'Win rate')],
            ['kd', t('m_kd', 'K/D')],
            ['adr', t('col_adr', 'ADR')],
            ['kast', t('col_kast', 'KAST')],
            ['hs_pct', t('headshots', 'Headshots')],
            ['accuracy', t('m_acc', 'Accuracy')],
            ['open_win_pct', t('opening_win_rate', 'Opening win rate')],
          ]}
        />
      </section>
    </>
  )
}

/* ------------------------------------------------------------------ progress */

function ProgressModule({
  summary,
  trends,
  matches,
  more,
  ratingBands,
}: {
  summary?: DataRow
  trends: Record<string, DataRow[]>
  matches: DataRow[]
  more: Record<string, unknown>
  ratingBands?: [number, number, number]
}) {
  const { t } = useTranslations()
  const empty = t('no_data', 'No data for the selected filters.')
  const form = obj(more.form)
  const last = rows(form.last)
  const [streakKind, streakLen] = Array.isArray(form.streak) ? (form.streak as [string, number]) : [null, 0]
  const multi = obj(more.multikills)
  const mk = obj(multi.k)
  const mRounds = num(multi.rounds) ?? 0
  const records = rows(more.records)
  const resultLabels = { win: t('form_w', 'W'), loss: t('form_l', 'L'), tie: t('form_d', 'D') }
  return (
    <>
      <div className="panel-grid">
        <Panel title={t('dash_form', 'Form')} aside={`${form.w ?? 0}–${form.l ?? 0}${form.t ? `–${form.t}` : ''}`}>
          <FormStrip
            labels={resultLabels}
            games={last.map((g, i) => ({
              key: String(g.demo_id ?? i),
              result: typeof g.result === 'string' ? g.result : null,
              title: `${prettyMap(g.map)} ${Array.isArray(g.score) ? g.score.join(':') : ''}`,
              href: g.demo_id ? `/match/${encodeURIComponent(String(g.demo_id))}/overview` : undefined,
            }))}
          />
          <StatTiles
            columns={2}
            items={[
              {
                key: 'streak',
                label: t('form_streak', 'Current streak'),
                value: `${streakLen ?? 0} ${streakKind === 'win' ? resultLabels.win : streakKind === 'loss' ? resultLabels.loss : ''}`,
                tone: streakKind === 'win' ? 'positive' : streakKind === 'loss' ? 'negative' : null,
              },
              { key: 'best', label: t('dash_rec_win_streak', 'Longest win streak'), value: String(form.best_streak ?? 0), tone: 'accent' },
            ]}
          />
        </Panel>
        <Panel title={t('dash_records', 'Personal bests')}>
          <StatTiles
            columns={2}
            items={records.map((r): StatItem => ({
              key: String(r.id),
              label: t(`dash_rec_${r.id}`, String(r.id)),
              value: r.id === 'win_streak' ? String(r.value) : fmtMetric(String(r.id), num(r.value) ?? NaN),
              sub: r.map ? prettyMap(r.map) : undefined,
            }))}
          />
        </Panel>
      </div>
      <RatingDistribution rows={trends.rating ?? []} bands={ratingBands} t={t} />
      <TrendSection values={summary?.cur} trends={trends} metrics={['rating', 'kd', 'adr', 'kast', 'win_rate']} />
      <div className="panel-grid">
        <Panel title={t('progress_multikills', 'Multikills')} aside={`${mRounds} ${t('dc_rounds_n', 'rounds')}`}>
          <Columns
            empty={empty}
            height={150}
            items={['1', '2', '3', '4', '5'].map((k) => ({
              key: k,
              label: `${k}K`,
              value: num(mk[k]),
              text: String(mk[k] ?? 0),
              title: mRounds ? fmtPct(((num(mk[k]) ?? 0) / mRounds) * 100, 1) : undefined,
              tone: Number(k) >= 3 ? ('accent' as const) : ('info' as const),
            }))}
          />
        </Panel>
        <Panel title={t('progress_clutches', 'Clutches')}>
          <Meters
            empty={empty}
            max={100}
            items={rows(more.clutches).map((r) => ({
              key: String(r.x),
              label: `1v${r.x}`,
              value: num(r.pct),
              text: fmtPct(num(r.pct), 0),
              sub: `${r.won ?? 0}/${r.att ?? 0}`,
              tone: (num(r.won) ?? 0) > 0 ? ('positive' as const) : ('muted' as const),
            }))}
          />
        </Panel>
      </div>
      <section className="content-section">
        <SectionTitle title={t('progress_match_history', 'Match history')} />
        <RowsTable
          settingsKey="dashboard-match-history"
          rows={matches}
          ratingBands={ratingBands}
          columns={[
            ['played_at', t('date', 'Date')],
            ['map', t('col_mmap', 'Map')],
            ['result', t('col_result', 'Result')],
            ['score', t('score', 'Score')],
            ['rating', t('col_rating', 'Rating')],
            ['kills', t('col_kills', 'Kills')],
            ['deaths', t('col_deaths', 'Deaths')],
            ['kd', t('m_kd', 'K/D')],
            ['adr', t('col_adr', 'ADR')],
            ['hs_pct', t('headshots', 'Headshots')],
          ]}
        />
      </section>
    </>
  )
}

/* ------------------------------------------------------------------ shared */

function RatingDistribution({ rows: history, bands, t }: { rows: DataRow[]; bands?: [number, number, number]; t: Translate }) {
  const [excellent, good, bad] = bands ?? [1.4, 1.1, 0.9]
  const counts: Record<GradeLevel, number> = { excellent: 0, good: 0, normal: 0, poor: 0 }
  let total = 0
  for (const row of history) {
    const value = num(row.value)
    if (value == null) continue
    const level = gradeMetric(value, { excellent, good, bad })
    if (level) {
      counts[level] += 1
      total += 1
    }
  }
  const bandsView: Array<{ level: GradeLevel; label: string }> = [
    { level: 'excellent', label: t('grade_excellent', 'Excellent') },
    { level: 'good', label: t('grade_good', 'Good') },
    { level: 'normal', label: t('grade_normal', 'Average') },
    { level: 'poor', label: t('grade_poor', 'Needs work') },
  ]
  return (
    <section className="rating-distribution">
      <header>
        <div>
          <span className="eyebrow">{t('progress_rating_tiers', 'RATING TIERS')}</span>
          <h2>{t('rating_distribution', 'Rating distribution')}</h2>
          <p>
            {t(
              'rating_distribution_note',
              'Your match-level HLTV Rating 1.0, grouped by the editable benchmark bands. This is not a FACEIT or Premier rank.',
            )}
          </p>
        </div>
        <strong>
          {total}
          <small> {t('module_matches', 'matches')}</small>
        </strong>
      </header>
      <div className="rating-distribution-grid">
        {bandsView.map(({ level, label }) => (
          <article className={`rating-distribution-item rating-${level}`} key={level}>
            <span>{label}</span>
            <strong>{counts[level]}</strong>
            <small>{total ? `${Math.round((counts[level] / total) * 100)}%` : '—'}</small>
          </article>
        ))}
      </div>
    </section>
  )
}

function TrendSection({
  trends,
  metrics,
  values,
  className = 'trend-grid',
  descriptions,
  deltas,
  sparkline = false,
}: {
  trends: Record<string, DataRow[]>
  metrics: string[]
  values?: unknown
  className?: string
  descriptions?: Record<string, string>
  deltas?: DataRow
  sparkline?: boolean
}) {
  return (
    <section className={className}>
      {metrics.map((metric, index) => (
        <TrendCard
          key={metric}
          metric={metric}
          total={num(obj(values)[metric])}
          rows={trends[metric] ?? []}
          description={descriptions?.[metric]}
          delta={num(deltas?.[metric])}
          sparkline={sparkline}
          colorIndex={index + 1}
        />
      ))}
    </section>
  )
}

function TrendCard({
  metric,
  total,
  rows: points0,
  description,
  delta,
  sparkline = false,
  colorIndex = 1,
}: {
  metric: string
  total?: number | null
  rows: DataRow[]
  description?: string
  delta?: number | null
  sparkline?: boolean
  colorIndex?: number
}) {
  const { t, language } = useTranslations()
  const navigate = useNavigate()
  const points = points0.map((row) => {
    const result = row.result === 'win' ? t('form_w', 'W') : row.result === 'loss' ? t('form_l', 'L') : row.result === 'tie' ? t('form_d', 'D') : ''
    const score = Array.isArray(row.score) ? row.score.join(':') : ''
    const label = [typeof row.date === 'string' ? row.date.slice(0, 10) : '', prettyMap(row.map), result, score].filter(Boolean).join(' · ')
    return {
      value: finite(row.value),
      roll: finite(row.roll),
      label: label || `#${row.i ?? ''}`,
      demoId: typeof row.demo_id === 'string' ? row.demo_id : undefined,
    }
  })
  const headline = total ?? points.findLast((p) => p.value != null)?.value
  const format = (v: number) => fmtMetric(metric, v)
  const openMatch = (demoId: string) => navigate(`/match/${encodeURIComponent(demoId)}/overview`)
  const sparkPoints: SparkPoint[] = points0.map((row) => ({
    value: finite(row.value),
    demo_id: typeof row.demo_id === 'string' ? row.demo_id : '',
    map: prettyMap(row.map),
    date: typeof row.date === 'string' ? row.date.slice(0, 10) : '',
    result: typeof row.result === 'string' ? row.result : '',
    score: Array.isArray(row.score) && row.score.length === 2 ? ([Number(row.score[0]), Number(row.score[1])] as [number, number]) : null,
  }))
  if (sparkline)
    return (
      <MetricTrendCard
        className="aim-trend-card"
        label={metricLabel(metric, t)}
        value={headline == null ? '—' : format(headline)}
        delta={delta}
        lowerIsBetter={metric === 'aim_err'}
        points={sparkPoints}
        formatValue={(value) => (value == null ? '—' : format(value))}
        resultLabel={(result) => t(`result_${result}`, result)}
        locale={language}
        openChartLabel={t('metric_chart_expand', 'Expand graph')}
        openMatchLabel={t('dash_open_match', 'Open match')}
        closeLabel={t('metric_chart_close', 'Close chart')}
        helpText={t('metric_chart_help', 'Each point is one match. Select a match to inspect its details, then open it.')}
        detailText={description}
        historyLabel={t('metric_chart_history', 'Match history')}
        matchesLabel={t('module_matches', 'matches')}
        colorIndex={colorIndex}
      />
    )
  return (
    <article className="trend-card">
      <div>
        <span>{metricLabel(metric, t)}</span>
        <strong>{headline == null ? '—' : format(headline)}</strong>
      </div>
      {points.filter((p) => p.value != null).length > 1 ? (
        <TrendChart
          points={points}
          format={format}
          valueName={t('trend_value', 'Match')}
          rollName={t('trend_roll', '5-match mean')}
          onPointClick={openMatch}
        />
      ) : (
        <div className="trend-empty">{t('dash_no_samples', 'Not enough samples')}</div>
      )}
      <small>
        {points0.length} {t('module_matches', 'matches')}
      </small>
    </article>
  )
}

function Funnel({ value, t }: { value: unknown; t: Translate }) {
  const f = obj(value)
  const base = num(f.base) ?? 0
  if (!base) return <div className="panel-empty">{t('no_data', 'No data for the selected filters.')}</div>
  const steps: MeterItem[] = [
    { key: 'base', label: t('dc_fn_deaths', 'Deaths'), value: base, text: String(base), sub: '100%', tone: 'muted' },
    {
      key: 'zone',
      label: t('dc_fn_in_zone', 'In trade zone'),
      value: num(f.in_zone),
      text: String(f.in_zone ?? 0),
      sub: fmtPct(((num(f.in_zone) ?? 0) / base) * 100, 0),
      tone: 'info',
    },
    {
      key: 'avenged',
      label: t('dc_fn_avenged', 'Avenged'),
      value: num(f.avenged),
      text: String(f.avenged ?? 0),
      sub: fmtPct(((num(f.avenged) ?? 0) / base) * 100, 0),
      tone: 'positive',
    },
  ]
  return <Meters items={steps} max={base} empty="" />
}

function firstItems(value: unknown, t: Translate): MeterItem[] {
  return rows(value).map((r) => ({
    key: String(r.case),
    label: enumLabel('case', String(r.case), t),
    value: num(r.wr),
    text: fmtPct(num(r.wr), 0),
    sub: `${r.wins ?? 0}/${r.n ?? 0}`,
    tone: tier(num(r.wr), 55, 45),
  }))
}

function lossItems(value: unknown, t: Translate): MeterItem[] {
  return rows(value)
    .sort((a, b) => (num(b.n) ?? 0) - (num(a.n) ?? 0))
    .map((r, i) => ({
      key: String(r.cause),
      label: enumLabel('cause', String(r.cause), t),
      value: num(r.share),
      text: fmtPct(num(r.share), 0),
      sub: `n=${r.n ?? 0}`,
      tone: i === 0 ? ('negative' as const) : ('muted' as const),
    }))
}

function standItem(key: string, label: string, value: unknown, t: Translate): StatItem {
  const [n, wins, wr] = Array.isArray(value) ? (value as number[]) : []
  return { key, label, value: fmtPct(wr ?? null, 0), sub: `${wins ?? 0}/${n ?? 0} ${t('module_duels', 'duels')}`, tone: tier(wr, 55, 45) }
}

function SectionTitle({ title }: { title: string }) {
  return (
    <div className="section-heading">
      <h2>{title}</h2>
    </div>
  )
}
function obj(value: unknown): DataRow {
  return value && typeof value === 'object' && !Array.isArray(value) ? (value as DataRow) : {}
}
function rows(value: unknown): DataRow[] {
  return Array.isArray(value) ? value.filter((row): row is DataRow => Boolean(row) && typeof row === 'object' && !Array.isArray(row)) : []
}
function num(value: unknown): number | null {
  return finite(value)
}
function pair(value: unknown): [number | null, number | null] {
  return Array.isArray(value) ? [finite(value[0]), finite(value[1])] : [null, null]
}
function weightedRate(rows0: DataRow[], key: string): number | null {
  const rowsWithRate = rows0.filter((row) => num(row[key]) != null && (num(row.n) ?? 0) > 0)
  const count = rowsWithRate.reduce((sum, row) => sum + (num(row.n) ?? 0), 0)
  return count ? rowsWithRate.reduce((sum, row) => sum + (num(row[key]) ?? 0) * (num(row.n) ?? 0), 0) / count : null
}
