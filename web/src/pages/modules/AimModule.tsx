import { PAGE_TRENDS } from '../../lib/dashboard'
import { enumLabel, finite } from '../../lib/cells'
import { fmtDeg, fmtPct } from '../../lib/fmt'
import { useTranslations, type Translate } from '../../lib/i18n'
import { HitDistribution } from '../../components/HitDistribution'
import { ScoreBreakdown } from '../../components/ScoreBreakdown'
import { Columns, Panel, tier, type StatItem } from '../../components/viz'
import { type DataRow, TrendSection, SectionTitle, obj, rows, num } from './shared'

const ERR_ORDER = ['e1', 'e13', 'e36', 'e6']

const SPEED_EDGES = [0, 50, 80, 150, 250]

export function AimModule({ data, trends, summary, duels }: { data: DataRow; trends: Record<string, DataRow[]>; summary: DataRow; duels: number }) {
  const { t } = useTranslations()
  const empty = t('no_data', 'No data for the selected filters.')
  const cond = obj(data.cond)
  const byErr = rows(cond.by_err).sort((a, b) => ERR_ORDER.indexOf(String(a.bin)) - ERR_ORDER.indexOf(String(b.bin)))
  const speed = rows(data.speed_acc).filter((r) => (num(r.n) ?? 0) > 0)
  const scores = obj(data.scores)
  const hitgroups = rows(data.hitgroups)
    .map((row) => ({ zone: String(row.zone), hits: num(row.hits) ?? 0, damage: num(row.dmg) ?? 0, share: num(row.share) ?? 0 }))
    .sort((a, b) => b.hits - a.hits)
  return (
    <>
      <ScoreBreakdown
        help={t('help_dc_score_aim', '0–100 from your aim numbers against the benchmarks. Open it to see the parts.')}
        title={t('dc_score_aim', 'Aim score')}
        score={num(scores.aim)}
        parts={rows(scores.aim_parts)
          .map((part) => ({ part: String(part.part), value: num(part.value) ?? 0, weight: num(part.weight) ?? 0 }))
          .filter((part) => part.weight > 0)}
        t={t}
        emptyLabel={empty}
      />
      <AimHero
        firstAcc={num(obj(summary.cur).first_acc)}
        aimErr={num(obj(summary.cur).aim_err)}
        accuracy={num(obj(summary.cur).accuracy)}
        headShare={num(hitgroups.find((r) => r.zone === 'head')?.share)}
        speed={speed}
        duels={duels}
        t={t}
      />
      <ErrorAndPlacement byErr={byErr} hitgroups={hitgroups} empty={empty} t={t} />
      <LadderPanel ladder={rows(data.ladder)} empty={empty} t={t} />
      <ControlPanels speed={speed} cond={cond} risky={obj(data.risky_val)} empty={empty} t={t} />
      <BiasPanel bias={obj(data.bias)} t={t} />
      <AimTrends trends={trends} summary={summary} t={t} />
    </>
  )
}

type AimProps = { t: Translate }
type HitGroups = { zone: string; hits: number; damage: number; share: number }[]

// win rate by first-shot error, and where the hits land
function ErrorAndPlacement({ byErr, hitgroups, empty, t }: AimProps & { byErr: DataRow[]; hitgroups: HitGroups; empty: string }) {
  const errLow = byErr.filter((r) => ['e1', 'e13'].includes(String(r.bin)))
  const errHigh = byErr.find((r) => r.bin === 'e6')
  const lowErrWr = weightedRate(errLow, 'wr')
  const errGap = lowErrWr != null && num(errHigh?.wr) != null ? lowErrWr - (num(errHigh?.wr) ?? 0) : null
  return (
    <div className="panel-grid aim-analysis-grid">
      <Panel
        className="span-4"
        help={t('help_dc_wr_by_err', 'Duels grouped by how far the crosshair was from the enemy at your first shot. Each bar is the share you won.')}
        title={t('dc_wr_by_err', 'Win rate vs aim error')}
        aside={t('dc_err_units', 'First-shot aim error · degrees')}
      >
        <Columns
          empty={empty}
          max={100}
          items={byErr.map((r) => ({
            key: String(r.bin),
            label: enumLabel('bin', String(r.bin), t),
            value: num(r.wr),
            text: fmtPct(num(r.wr), 0),
            sub: `${r.wins ?? 0}/${r.n ?? 0}`,
            tone: tier(num(r.wr), 55, 45),
          }))}
        />
        <p className="aim-panel-note">
          {t('aim_error_reading', 'Each bar groups duels by first-shot crosshair error; bar length is duel win rate. The count is the sample size.')}
        </p>
        {errGap != null && (
          <p className="aim-insight-line">
            <b>{fmtPct(lowErrWr, 0)}</b> {t('aim_err_under', 'win rate at ≤3° vs')} <b>{fmtPct(num(errHigh?.wr), 0)}</b>{' '}
            {t('aim_err_over', 'above 6°')} · {t('aim_gap_points', 'a {n}-point difference').replace('{n}', Math.abs(errGap).toFixed(0))}
          </p>
        )}
      </Panel>
      <Panel
        className="aim-hit-placement span-4"
        help={t('help_aim_hit_placement', 'Where on the body your bullets land. More head means kills with fewer shots.')}
        title={t('aim_hit_placement', 'Hit placement')}
        aside={t('aim_hit_panel_aside', 'Hits · damage · share')}
      >
        <HitDistribution groups={hitgroups} t={t} />
      </Panel>
    </div>
  )
}

function LadderPanel({ ladder, empty, t }: AimProps & { ladder: DataRow[]; empty: string }) {
  const ladderMax = Math.max(0, ...ladder.map((r) => num(r.shots) ?? 0))
  return (
    <Panel
      className="aim-ladder-panel span-8"
      help={t('help_dc_ladder', 'Accuracy of the 1st, 2nd, 3rd… bullet of a burst. Shows where your spray falls apart.')}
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
            tone: r.idx === 1 ? ('accent' as const) : ('normal' as const),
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
  )
}

// accuracy by movement speed, and the standing / moving / risky-shot split
function ControlPanels({ speed, cond, risky, empty, t }: AimProps & { speed: DataRow[]; cond: DataRow; risky: DataRow; empty: string }) {
  const [riskyN, riskyAcc] = pair(risky.risky)
  const [safeN, safeAcc] = pair(risky.safe)
  return (
    <div className="panel-grid aim-control-grid">
      <Panel
        className="span-4 aim-speed"
        help={t('help_dc_acc_by_speed', 'How often the first shot hits, by how fast you were moving. Slower should mean more accurate.')}
        title={t('dc_acc_by_speed', 'First-shot accuracy by movement speed')}
        aside="u/s"
      >
        <Columns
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
              sub: String(r.n ?? 0),
              title: `${r.n ?? 0} ${t('dc_shots_n', 'shots')}`,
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
      <Panel
        className="span-4"
        help={t('help_aim_discipline_title', 'Whether you win more standing or moving, and how often shots with a high miss risk land.')}
        title={t('aim_discipline_title', 'Control and shot discipline')}
        aside={t('accuracy', 'Shot accuracy')}
      >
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
  )
}

function BiasPanel({ bias, t }: AimProps & { bias: DataRow }) {
  return (
    <Panel
      className="aim-bias-panel span-6"
      help={t('help_dc_bias_card', 'Which way your crosshair has to travel to the target at the first shot. The centre is perfect.')}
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
  )
}

function AimTrends({ trends, summary, t }: AimProps & { trends: Record<string, DataRow[]>; summary: DataRow }) {
  return (
    <section className="aim-trend-section span-6">
      <SectionTitle help={t('help_aim_history_title', 'Your aim numbers match by match.')} title={t('aim_history_title', 'Aim over time')} />
      <p className="aim-panel-note aim-trend-note">
        {t('aim_trend_explainer', 'Each point is one match. Open a graph to inspect match values and comparisons.')}
      </p>
      <TrendSection
        values={summary.cur}
        className="trend-grid aim-trend-grid"
        trends={trends}
        metrics={PAGE_TRENDS.aim}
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
  )
}

function AimHero({
  firstAcc,
  aimErr,
  accuracy,
  headShare,
  speed,
  duels,
  t,
}: {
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
  return (
    <section className="aim-hero">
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
        <AimMetric label={t('median_error', 'Median error')} value={fmtDeg(aimErr, 2)} />
        <AimMetric label={t('aim_hit_accuracy', 'Overall accuracy')} value={fmtPct(accuracy, 1)} />
        <AimMetric label={t('aim_head_share', 'Head share of hits')} value={fmtPct(headShare, 1)} />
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
        aria-label={`${t('dc_bias_yaw', 'dYaw bias (median)')}: ${fmtDeg(yaw, 2)}, ${t('dc_bias_pitch', 'dPitch bias (median)')}: ${fmtDeg(pitch, 2)}`}
      >
        <rect x="20" y="12" width="400" height="146" rx="8" className="aim-bias-field" />
        <path d="M220 22v126M30 86h380" className="aim-bias-axis" />
        <circle cx="220" cy="86" r="5" className="aim-bias-center" />
        <g aria-label={t('aim_bias_all_points', 'Every first shot')} className="aim-bias-cloud">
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
            label={t('dc_bias_yaw', 'dYaw bias (median)')}
            value={fmtDeg(yaw, 2)}
            sample={yaw >= 0 ? t('dc_left', 'Left') : t('dc_right', 'Right')}
          />
          <AimMetric
            label={t('dc_bias_pitch', 'dPitch bias (median)')}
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

function standItem(key: string, label: string, value: unknown, t: Translate): StatItem {
  const [n, wins, wr] = Array.isArray(value) ? (value as number[]) : []
  return { key, label, value: fmtPct(wr ?? null, 0), sub: `${wins ?? 0}/${n ?? 0} ${t('module_duels', 'duels')}`, tone: tier(wr, 55, 45) }
}

function pair(value: unknown): [number | null, number | null] {
  return Array.isArray(value) ? [finite(value[0]), finite(value[1])] : [null, null]
}

function weightedRate(rows0: DataRow[], key: string): number | null {
  const rowsWithRate = rows0.filter((row) => num(row[key]) != null && (num(row.n) ?? 0) > 0)
  const count = rowsWithRate.reduce((sum, row) => sum + (num(row.n) ?? 0), 0)
  return count ? rowsWithRate.reduce((sum, row) => sum + (num(row[key]) ?? 0) * (num(row.n) ?? 0), 0) / count : null
}
