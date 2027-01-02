import { useState } from 'react'
import { enumLabel, prettyMap } from '../../lib/cells'
import { fmtPct } from '../../lib/fmt'
import { useTranslations, type Translate } from '../../lib/i18n'
import { Panel, Split } from '../../components/viz'
import { RowsTable } from '../../components/RowsTable'
import { ShareBar } from '../../components/ShareBar'
import { NearAlone, RateByStep, Spread } from './DuelCharts'
import { Segmented } from '../match/TeamTables'
import { type DataRow, Funnel, obj, rows, num } from './shared'

type Props = { t: Translate }

const ERR_LABELS: Record<string, string> = { e1: '0–1°', e13: '1–3°', e36: '3–6°', e6: '6°+' }

const ADVICE: Record<string, [string, string]> = {
  blinded: ['duo_fix_blinded', 'Turn away from flashes and do not take a fight while blind or slowed.'],
  opponent_first: ['duo_fix_first', 'Pre-aim the angle and peek with a flash, so you shoot first.'],
  bad_aim: ['duo_fix_aim', 'Keep the crosshair at head height where the opponent appears.'],
  moving: ['duo_fix_moving', 'Stop before the first shot.'],
  spray: ['duo_fix_spray', 'Practise spray control and pick the distance that suits the weapon.'],
}

const TONES = ['me', 'opp', 'simultaneous'] as const

const pct = (value: unknown) => (num(value) == null ? '—' : fmtPct(num(value), 0))
export function DuelsModule({ data, byBand, byType }: { data: DataRow; byBand: DataRow[]; byType: DataRow[] }) {
  const { t } = useTranslations()
  const cond = obj(data.cond)
  const first = rows(cond.by_first)
  const total = first.reduce((sum, r) => sum + (num(r.n) ?? 0), 0)
  const wins = first.reduce((sum, r) => sum + (num(r.wins) ?? 0), 0)
  if (!total) return <div className="duo-page panel-empty">{t('no_data', 'No data for the selected filters.')}</div>

  const rate = (wins / total) * 100
  const bands = rows(cond.by_band)
  const weakest = bands.filter((r) => (num(r.n) ?? 0) >= 15).sort((a, b) => (num(a.wr) ?? 100) - (num(b.wr) ?? 100))[0]
  const losses = rows(data.loss).sort((a, b) => (num(b.n) ?? 0) - (num(a.n) ?? 0))
  const lossTotal = losses.reduce((sum, r) => sum + (num(r.n) ?? 0), 0)

  return (
    <div className="duo-page">
      <section className="duo-tiles">
        <div className="duo-tile duo-tile--main">
          <strong>{fmtPct(rate, 0)}</strong>
          <span>{t('dc_wr_of_duels', 'Duel win rate')}</span>
          <small>
            {wins} {t('duo_won', 'won')} · {total - wins} {t('duo_lost', 'lost')}
          </small>
        </div>
        {losses[0] && lossTotal > 0 && (
          <div className="duo-tile duo-tile--reason">
            <strong>{fmtPct(((num(losses[0].n) ?? 0) / lossTotal) * 100, 0)}</strong>
            <span>
              {t('duo_main_reason', 'Main reason you lose')}: {enumLabel('cause', String(losses[0].cause), t)}
            </span>
            {ADVICE[String(losses[0].cause)] && <small>{t(...ADVICE[String(losses[0].cause)])}</small>}
          </div>
        )}
        {weakest && (
          <div className="duo-tile duo-tile--range">
            <strong>{pct(weakest.wr)}</strong>
            <span>
              {t('duo_weak_range', 'Weakest distance')}: {enumLabel('band', String(weakest.band), t)}
            </span>
          </div>
        )}
        {num(data.classified) != null && (
          <div className="duo-tile">
            <strong>{fmtPct((num(data.classified) ?? 0) * 100, 0)}</strong>
            <span>{t('dc_classified_share', 'classified: {v}').replace(': {v}', '')}</span>
          </div>
        )}
      </section>

      <section className="duo-card">
        <h3>{t('dc_wr_by_band', 'Win rate by distance')}</h3>
        <ShareBar
          segments={bands.map((r, i) => ({
            key: String(r.band),
            label: enumLabel('band', String(r.band), t),
            tone: TONES[i % 3],
            n: r.n,
            wins: r.wins,
            wr: r.wr,
          }))}
        />
      </section>

      <section className="duo-card">
        <h3>{t('dc_who_first', 'Who fired first')}</h3>
        <ShareBar
          segments={TONES.flatMap((tone) => {
            const r = first.find((row) => row.case === tone)
            return r ? [{ key: tone, tone, label: enumLabel('case', tone, t), n: r.n, wins: r.wins, wr: r.wr }] : []
          })}
        />
      </section>

      <div className="panel-grid">
        <Panel title={t('duo_spread_distance', 'At what distance you fight')}>
          <Spread values={valuesOf(data.dist_d)} step={200} unit="" name={t('duel_count', 'Duels')} marks={[500, 1500]} />
        </Panel>
        <Panel title={t('duo_spread_time', 'How long a duel lasts')}>
          <Spread values={valuesOf(data.dist_dur).map((v) => v * 1000)} step={100} unit=" ms" name={t('duel_count', 'Duels')} />
        </Panel>
      </div>

      <Conditions cond={cond} iso={obj(data.iso)} t={t} />

      <div className="panel-grid">
        <Panel
          help={t('help_dc_why_lose', 'Every lost duel is given one most likely reason. The bar is the whole of your losses.')}
          title={t('dc_why_lose', 'Why I lose duels')}
          aside={t('dc_share_title', 'Share of lost duels, %')}
        >
          <Split empty={t('no_data', 'No data for the selected filters.')} items={lossItems(data.loss, t)} />
        </Panel>
        <Panel
          help={t('help_dc_trade_funnel', 'Of your deaths: how many happened close to a teammate, and how many of those were avenged.')}
          title={t('dc_trade_funnel', 'Trade funnel')}
        >
          <Funnel value={data.funnel} t={t} />
        </Panel>
      </div>

      <LossMatrix data={data} t={t} />

      <section className="content-section duel-table">
        <h2>{t('duels_distance_bands', 'Duel distance bands')}</h2>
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
      <section className="content-section duel-table">
        <h2>{t('duels_types', 'Duel types')}</h2>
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
    </div>
  )
}

function valuesOf(distribution: unknown): number[] {
  const values = obj(distribution).values
  return Array.isArray(values) ? values.filter((v): v is number => typeof v === 'number') : []
}

function lossItems(value: unknown, t: Translate) {
  return rows(value)
    .sort((a, b) => (num(b.n) ?? 0) - (num(a.n) ?? 0))
    .map((r) => ({ key: String(r.cause), label: enumLabel('cause', String(r.cause), t), value: num(r.n) }))
}

/** Duel win rate under different conditions: aim, movement, teammates. */
function Conditions({ cond, iso, t }: Props & { cond: DataRow; iso: DataRow }) {
  // standing and moving arrive as [duels, wins, win rate]
  const triple = (value: unknown) => (Array.isArray(value) ? value : [])
  const standing = triple(cond.standing)
  const moving = triple(cond.moving)
  return (
    <div className="panel-grid">
      <Panel title={t('duo_by_error', 'Win rate by aim error at the shot')}>
        <RateByStep
          count={t('duel_count', 'Duels')}
          rate={t('dc_wr_of_duels', 'Duel win rate')}
          data={rows(cond.by_err).map((r) => ({ label: ERR_LABELS[String(r.bin)] ?? String(r.bin), n: num(r.n) ?? 0, wr: num(r.wr) }))}
        />
      </Panel>
      <section className="duo-card">
        <h3>{t('duo_by_movement', 'Win rate by movement')}</h3>
        <ShareBar
          segments={[
            { key: 'standing', tone: 'me', label: t('dc_wr_standing', 'Standing / slow'), n: standing[0], wins: standing[1], wr: standing[2] },
            { key: 'moving', tone: 'opp', label: t('dc_wr_moving', 'Moving'), n: moving[0], wins: moving[1], wr: moving[2] },
          ]}
        />
        <h3>{t('duo_by_team', 'Teammates and trades')}</h3>
        <NearAlone
          near={t('duo_near', 'Teammate near')}
          alone={t('duo_alone', 'Alone')}
          data={[
            { label: t('duo_open_rate', 'Opening duels won'), near: num(iso.open_wr_near), alone: num(iso.open_wr_far) },
            { label: t('duo_traded_rate', 'Deaths traded'), near: num(iso.traded_in_zone), alone: num(iso.traded_alone) },
          ]}
        />
      </section>
    </div>
  )
}

/** Loss reasons split by map, side or weapon: where each mistake happens. */
function LossMatrix({ data, t }: Props & { data: DataRow }) {
  const [by, setBy] = useState<'map' | 's' | 'w'>('map')
  const cells = rows(data[by === 'map' ? 'loss_map' : by === 's' ? 'loss_side' : 'loss_weapon'])
  const causes = [...new Set(cells.map((c) => String(c.cause)))]
  const totals = new Map<string, number>()
  for (const cell of cells) totals.set(String(cell[by]), (totals.get(String(cell[by])) ?? 0) + (num(cell.n) ?? 0))
  const keys = [...totals.entries()].sort((a, b) => b[1] - a[1]).slice(0, 10)
  if (!keys.length) return null
  return (
    <section className="duo-card">
      <h3>{t('duo_matrix', 'Where each loss reason happens')}</h3>
      <Segmented
        value={by}
        onChange={setBy}
        options={[
          ['map', t('col_mmap', 'Map')],
          ['s', t('duo_side', 'Side')],
          ['w', t('duo_weapon', 'Weapon')],
        ]}
      />
      <div className="duo-scroll">
        <table className="duo-matrix">
          <thead>
            <tr>
              <th />
              <th>{t('duo_lost', 'lost')}</th>
              {causes.map((cause) => (
                <th key={cause}>{enumLabel('cause', cause, t)}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {keys.map(([key, lost]) => (
              <tr key={key}>
                <th>{by === 'map' ? prettyMap(key) : key}</th>
                <td>{lost}</td>
                {causes.map((cause) => {
                  const share = num(cells.find((c) => String(c[by]) === key && c.cause === cause)?.share) ?? 0
                  return (
                    <td key={cause} className={`heat-${share >= 45 ? 3 : share >= 25 ? 2 : share >= 10 ? 1 : 0}`}>
                      {fmtPct(share, 0)}
                    </td>
                  )
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  )
}
